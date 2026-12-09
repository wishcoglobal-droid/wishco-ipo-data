"""WishCo IPO Desk -- exchange Offer for Sale (OFS) data (owner 9 Dec 2026: full OFS section + Telegram).

Writes
  data/ofs.json       every OFS record (past + current) with today's price, worked-out status and after-OFS moves
  data/ofs_feed.txt   the same records, one per line, URL-encoded JSON ("OFS|<record>"), so the IPO Desk sheet can
                      IMPORTDATA it without the import breaking quotes or commas (tab 'GMP Feed', column E)
Sources
  1 data/ofs.json itself (records already known) + engine/ofs_seed.py (owner's sheet 'OFS Desk Data', 9 Dec 2026)
  2 Zerodha OFS bulletins (one page per month): scrip, exchange, non-retail / retail day, floor price, retail cut-off,
    retail maximum quantity.  New scrips become new records; known ones get their cut-off and quantity filled.
  3 Yahoo Finance daily chart (.NS, else .BO): today's price, previous close, close before day T, and the close
    1 / 5 / 20 trading days after the retail day (moves vs the retail cut-off) for finished OFS.
Nothing here guesses a number: a field a source does not give stays missing and the app / card show NA.
"""
import json, os, re, sys, datetime, urllib.parse
sys.path.insert(0, os.path.dirname(__file__))
from common import get, rows, num, now_ist, load, save, stamp
import ofs_seed
import ofsdisc   # retail discount from the OFS notice (owner 9 Dec 2026)

D = os.path.join(os.path.dirname(__file__), '..', 'data')
OUT = os.path.join(D, 'ofs.json')
FEED = os.path.join(D, 'ofs_feed.txt')
MONTHS = 'january february march april may june july august september october november december'.split()


def iso(d):
    return d.isoformat() if d else None


def pday(s):
    try:
        return datetime.date.fromisoformat(str(s)[:10])
    except Exception:
        return None


def next_work(d, n=1):
    while n > 0:
        d += datetime.timedelta(days=1)
        if d.weekday() < 5:
            n -= 1
    return d


def status(r, today):
    """upcoming | t (non-retail day) | t1 (retail day) | done"""
    T, T1 = pday(r.get('T')), pday(r.get('T1'))
    if not T:
        return 'done'
    if today < T:
        return 'upcoming'
    if today == T:
        return 't'
    if T1 and today == T1:
        return 't1'
    if T1 and today < T1:
        return 't'   # holiday between T and T+1
    return 'done'


# ---------------------------------------------------------------- Zerodha bulletins
def zerodha_pages(now):
    """[(url, year)] of OFS bulletins for this month and last month."""
    want = set()
    for k in (0, 1):
        m = (now.month - 1 - k) % 12
        y = now.year - (1 if now.month - 1 - k < 0 else 0)
        want.add((MONTHS[m], y))
    out = []
    try:
        h = get('https://zerodha.com/marketintel/bulletin/')
        for mid, mon, yr in re.findall(r'/marketintel/bulletin/(\d+)/offer-for-sale-ofs-([a-z]+)-(\d{4})', h):
            if (mon, int(yr)) in want:
                u = 'https://zerodha.com/marketintel/bulletin/%s/offer-for-sale-ofs-%s-%s' % (mid, mon, yr)
                if u not in [x[0] for x in out]:
                    out.append((u, int(yr)))
    except Exception as e:
        print('ofs: zerodha list failed', e)
    return out


def zdate(s, yr):
    m = re.match(r'\s*([A-Za-z]+)\s+(\d{1,2})', s or '')
    if not m:
        return None
    mon = m.group(1).lower()[:3]
    for i, M in enumerate(MONTHS):
        if M.startswith(mon):
            try:
                return datetime.date(yr, i + 1, int(m.group(2)))
            except ValueError:
                return None
    return None


def zerodha_rows(url, yr):
    """{scrip: {exch, T, T1, floor, cut, rq}}"""
    out = {}
    try:
        h = get(url)
    except Exception as e:
        print('ofs: zerodha page failed', url, e)
        return out
    for c in rows(h):
        if len(c) < 5 or not re.search(r'retail', c[1] if len(c) > 1 else '', re.I):
            continue
        m = re.match(r'\s*([A-Z0-9&\-]+)\s*\((NSE|BSE)\)', c[0])
        if not m:
            continue
        sc, ex = m.group(1), m.group(2)
        cat = c[1].lower()
        d = zdate(c[2], yr)
        R = out.setdefault(sc, {'exch': ex})
        if 'non' in cat:
            R['T'] = iso(d)
            f = num(c[4]) if len(c) > 4 else None
            if f:
                R['floor'] = f
        else:
            R['T1'] = iso(d)
            cut = num(c[5]) if len(c) > 5 else None
            q = num(c[6]) if len(c) > 6 else None
            if cut:
                R['cut'] = cut
            if q:
                R['rq'] = int(q)
            f = num(c[4]) if len(c) > 4 else None
            if f and 'floor' not in R:
                R['floor'] = f
    return out


# ---------------------------------------------------------------- prices
def chart(r):
    for sym in ([r['nse'] + '.NS'] if r.get('nse') else []) + ([r['bse'] + '.BO'] if r.get('bse') else []):
        try:
            j = json.loads(get('https://query1.finance.yahoo.com/v8/finance/chart/%s?range=3mo&interval=1d' % urllib.parse.quote(sym)))
            res = j['chart']['result'][0]
            ts = res.get('timestamp') or []
            cl = (res.get('indicators', {}).get('quote') or [{}])[0].get('close') or []
            days = []
            for t, c in zip(ts, cl):
                if c is not None:
                    days.append((datetime.datetime.fromtimestamp(t, datetime.timezone(datetime.timedelta(hours=5, minutes=30))).date(), round(c, 2)))
            meta = res.get('meta', {})
            return sym, days, meta.get('regularMarketPrice'), meta.get('chartPreviousClose')
        except Exception as e:
            print('ofs: price failed', sym, e)
    return None, [], None, None


def prices(r, today):
    sym, days, ltp, _ = chart(r)
    if not sym:
        return
    r['sym'] = sym
    if ltp:
        r['ltp'] = round(ltp, 2)
        r['ltp_at'] = stamp()
    before = [c for d, c in days if d < today]
    if before:
        r['last_close'] = before[-1]
    T, T1 = pday(r.get('T')), pday(r.get('T1'))
    if T:
        pre = [c for d, c in days if d < T]
        if pre:
            r['pre'] = pre[-1]
            r.setdefault('prev', pre[-1])
    ref = r.get('cut') or r.get('floor')
    if T1 and ref and today > T1:
        after = [(d, c) for d, c in days if d > T1]
        for k, n in (('d1', 1), ('d5', 5), ('d20', 20)):
            if len(after) >= n and r.get(k) is None:
                r[k] = round((after[n - 1][1] / ref - 1) * 100, 2)
                r[k + '_d'] = iso(after[n - 1][0])


# ---------------------------------------------------------------- main
def main():
    now = now_ist()
    today = now.date()
    old = load(OUT, {})
    R = {r['id']: r for r in (old.get('ofs') or [])}
    for r in ofs_seed.records():
        if r['id'] not in R:
            R[r['id']] = r
        else:
            for k, v in r.items():
                R[r['id']].setdefault(k, v)
    # Zerodha notices
    pages = {}
    for url, yr in zerodha_pages(now):
        try:
            pages[url] = get(url)
        except Exception:
            pass
        for sc, z in zerodha_rows(url, yr).items():
            T = z.get('T') or z.get('T1')
            if not T:
                continue
            rid = sc.lower() + '-' + T[:7]
            hit = R.get(rid) or next((x for x in R.values() if (x.get('nse') == sc or x.get('zscrip') == sc) and (x.get('T') or '')[:7] == T[:7]), None)
            if not hit:
                hit = R[rid] = {'id': rid, 'company': sc, 'zscrip': sc, 'exch': z['exch'], 'src': 'zerodha', 'first_seen': stamp()}
                if z['exch'] == 'NSE':
                    hit['nse'] = sc
            for k in ('T', 'T1', 'floor', 'cut', 'rq'):
                if z.get(k) is not None and hit.get(k) in (None, ''):
                    hit[k] = z[k]
            if z.get('cut') and hit.get('cut') != z['cut']:
                hit['cut'] = z['cut']
            hit.setdefault('sources', [])
            if url not in hit['sources']:
                hit['sources'].append(url)
    # prices: live window (from 10 days before T to 30 days after the retail day) and finished ones still missing moves
    for r in R.values():
        T1 = pday(r.get('T1') or r.get('T'))
        T = pday(r.get('T'))
        if not T:
            continue
        live = T - datetime.timedelta(days=10) <= today <= (T1 or T) + datetime.timedelta(days=30)
        miss = (T1 and today > T1 and r.get('d1') is None and (today - T1).days < 60)
        if live or miss:
            prices(r, today)
    L = sorted(R.values(), key=lambda r: (r.get('T') or '', r['id']))
    for r in L:
        r['status'] = status(r, today)
    for r in L:
        try:
            ofsdisc.check(r, today, pday, pages)
        except Exception as e:
            print('ofs: discount check failed', r['id'], e)
    out = {'updated': stamp(), 'count': len(L), 'ofs': L}
    save(OUT, out)
    os.makedirs(D, exist_ok=True)
    with open(FEED, 'w', encoding='utf-8') as f:
        f.write('OFSFEED|' + urllib.parse.quote(out['updated']) + '\n')
        for r in L:
            f.write('OFS|' + urllib.parse.quote(json.dumps(r, ensure_ascii=False, separators=(',', ':'))) + '\n')
    act = [r['id'] + ':' + r['status'] for r in L if r['status'] != 'done']
    print('ofs: %d records, live %s' % (len(L), ', '.join(act) or 'none'))


if __name__ == '__main__':
    main()
