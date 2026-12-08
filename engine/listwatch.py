"""WishCo IPO Desk -- IPO Listing Watch (TEST, owner 8 Dec 2026).  Standard library only.

Runs only on a day when an IPO (Mainboard or SME) lists.  From about 09:00 to 15:30 IST it watches every IPO listing
today and sends short Telegram cards to the owner, each with ONE clear action line:
  09:05  Listing today     -- issue price, GMP, expected price, circuit rule
  09:20  Pre-open          -- indicative price, buy vs sell quantity, trend  -> sell all / sell 50%
  09:38  Pre-open (last)   -- same, just before order entry closes (random close 09:45)
  10:15  First 15 minutes  -- price vs VWAP, volume vs shares offered      -> keep rest / sell rest
  any    Upper circuit hit / circuit queue falling / circuit broken / price below VWAP
  15:20  Day summary
Data:  pre-open  -> NSE pre-open page data (public)
       live      -> Dhan market quote API (secrets DHAN_CLIENT_ID, DHAN_ACCESS_TOKEN).  No key -> pre-open part only.
Every minute's readings are saved to data/listwatch/<date>.json, to test and tune the rules later.
All thresholds are first-version values marked TEST; they get tuned on real listing days.
"""
import csv, io, json, os, re, sys, time, http.cookiejar, urllib.request, gzip, datetime
sys.path.insert(0, os.path.dirname(__file__))
from common import load, save, now_ist
import alerts as A

D = os.path.join(os.path.dirname(__file__), '..', 'data')
DH_ID = os.environ.get('DHAN_CLIENT_ID', '').strip()
DH_TOK = os.environ.get('DHAN_ACCESS_TOKEN', '').strip()
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36'
TAG = '🧪 TEST · '
END_RUN = time.time() + 5 * 3600 + 45 * 60     # GitHub stops a job at 6 h; we hand over before that


def hm(t):
    return t.hour * 100 + t.minute


def inr(v):
    if v is None:
        return '—'
    return '₹' + ('%s' % format(float(v), ',.2f')).rstrip('0').rstrip('.')


def qty(v):
    return '—' if v is None else format(int(v), ',')


def words(n):
    n = re.sub(r'\(.*?\)', ' ', n.lower())
    n = re.sub(r'\b(limited|ltd|india|the)\b\.?', ' ', n)
    return [w for w in re.sub(r'[^a-z0-9]+', ' ', n).split() if w]


# ------------------------------------------------------------------ sources
_op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def nse_preopen():
    """{symbol: row} from NSE's public pre-open data (keys ALL and SME)."""
    out = {}
    for key in ('ALL', 'SME'):
        try:
            r = urllib.request.Request('https://www.nseindia.com/api/market-data-pre-open?key=' + key,
                                       headers={'User-Agent': UA, 'Accept': '*/*', 'Accept-Encoding': 'gzip', 'Referer': 'https://www.nseindia.com/'})
            with _op.open(r, timeout=20) as x:
                b = x.read()
                if x.headers.get('Content-Encoding') == 'gzip':
                    b = gzip.decompress(b)
            for d in json.loads(b.decode()).get('data', []):
                m, p = d.get('metadata', {}), (d.get('detail') or {}).get('preOpenMarket', {})
                out[m.get('symbol')] = {'name': m.get('identifier'), 'iep': p.get('IEP') or m.get('iep'), 'buy': p.get('totalBuyQuantity'),
                                        'sell': p.get('totalSellQuantity'), 'vol': p.get('totalTradedVolume') or m.get('finalQuantity'),
                                        'prev': m.get('previousClose'), 't': p.get('lastUpdateTime')}
        except Exception as e:
            print('pre-open', key, e)
    return out


_master = None


def dhan_master():
    global _master
    if _master is None:
        try:
            r = urllib.request.Request('https://images.dhan.co/api-data/api-scrip-master.csv', headers={'User-Agent': UA})
            with urllib.request.urlopen(r, timeout=60) as x:
                _master = list(csv.DictReader(io.StringIO(x.read().decode('utf-8', 'replace'))))
        except Exception as e:
            print('dhan master', e)
            return []
    return _master


def find_scrip(name):
    """Dhan security for an IPO name: (segment, security_id, symbol) or None.  NSE first, then BSE."""
    w = words(name)[:2]
    best = None
    for r in dhan_master():
        if r.get('SEM_SEGMENT') != 'E' or r.get('SEM_INSTRUMENT_NAME') != 'EQUITY':
            continue
        nm = words(r.get('SM_SYMBOL_NAME') or r.get('SEM_CUSTOM_SYMBOL') or '')
        if w and nm[:len(w)] == w:
            seg = 'NSE_EQ' if r.get('SEM_EXM_EXCH_ID') == 'NSE' else 'BSE_EQ'
            cand = (seg, r.get('SEM_SMST_SECURITY_ID'), r.get('SEM_TRADING_SYMBOL'))
            if seg == 'NSE_EQ':
                return cand
            best = best or cand
    return best


def dhan_quote(scrips):
    """{security_id: quote} for [(segment, id, symbol)]."""
    if not (DH_ID and DH_TOK and scrips):
        return {}
    body = {}
    for seg, sid, _ in scrips:
        body.setdefault(seg, []).append(int(sid))
    r = urllib.request.Request('https://api.dhan.co/v2/marketfeed/quote', data=json.dumps(body).encode(),
                               headers={'access-token': DH_TOK, 'client-id': DH_ID, 'Content-Type': 'application/json', 'Accept': 'application/json'})
    try:
        with urllib.request.urlopen(r, timeout=20) as x:
            j = json.loads(x.read().decode())
    except Exception as e:
        print('dhan quote', e)
        return {}
    out = {}
    for seg, m in (j.get('data') or {}).items():
        for sid, q in m.items():
            out[str(sid)] = {'ltp': q.get('last_price'), 'vwap': q.get('average_price'), 'vol': q.get('volume'),
                             'buy': q.get('buy_quantity'), 'sell': q.get('sell_quantity'),
                             'uc': q.get('upper_circuit_limit'), 'lc': q.get('lower_circuit_limit'),
                             'open': (q.get('ohlc') or {}).get('open'), 'high': (q.get('ohlc') or {}).get('high'),
                             'low': (q.get('ohlc') or {}).get('low')}
    return out


# ------------------------------------------------------------------ cards
def send_all(st, text):
    for chat in st.get('chats') or []:
        A.send(chat, TAG + text, parse='HTML')


def band_rule(i):
    if i.get('board') == 'SME':
        return 'SME: pre-open price capped 20% below to 90% above issue price; 5% circuit after listing'
    cr = (i.get('det') or {}).get('issue_cr')
    if cr is None:
        return 'Mainboard: circuit 5% (issue up to ₹250 Cr, trade-for-trade 10 days) or 20% (bigger issue)'
    return 'Mainboard: issue ₹%s Cr → circuit %s' % (cr, '20%' if cr > 250 else '5%, trade-for-trade for 10 days')


def preopen_view(w, rows_):
    """Decision from the pre-open readings so far."""
    last = rows_[-1]
    b, s, iep = last.get('buy') or 0, last.get('sell') or 0, last.get('iep')
    ratio = (b / s) if s else (99 if b else None)
    first = next((r['iep'] for r in rows_ if r.get('iep')), None)
    trend = None if not (first and iep) else ('rising' if iep > first * 1.005 else 'falling' if iep < first * 0.995 else 'flat')
    est = w['est']
    if ratio is None or not iep:
        act = 'No pre-open data yet — keep your usual plan (sell in pre-open)'
    elif ratio >= 1.5 and trend != 'falling' and (not est or iep >= est * 0.97):
        act = 'STRONG demand → sell 50%% in pre-open (limit ₹%s), keep 50%% for after listing' % iep
    elif ratio < 1 or trend == 'falling' or (est and iep < est * 0.9):
        act = 'WEAK → sell ALL in pre-open (limit ₹%s)' % iep
    else:
        act = 'NORMAL → sell ALL in pre-open (limit ₹%s)' % iep
    return ratio, trend, act


def card_head(w):
    return '<b>%s</b> · %s · issue %s' % (w['name'], w['board'], inr(w['price']))


# ------------------------------------------------------------------ main loop
def todays(ipos, today):
    out = []
    for i in ipos.get('ipos', []):
        if (i.get('listing') or (i.get('det') or {}).get('listing')) == today:
            price = i.get('high') or i.get('price')
            out.append({'name': i['name'], 'board': i.get('board') or '', 'exch': i.get('exch'), 'price': price,
                        'gmp': i.get('gmp'), 'est': i.get('est') or ((price or 0) + (i.get('gmp') or 0)) or None,
                        'issue_cr': (i.get('det') or {}).get('issue_cr'), 'ipo': i})
    return out


def main():
    test_now = None
    if '--at' in sys.argv:          # dry run at a given IST time, e.g. --at 2026-12-09T09:21
        test_now = datetime.datetime.fromisoformat(sys.argv[sys.argv.index('--at') + 1]).replace(tzinfo=now_ist().tzinfo)
    now = test_now or now_ist()
    today = now.date().isoformat()
    ipos = load(os.path.join(D, 'ipos.json'), {})
    W = todays(ipos, today)
    if not W:
        print('listwatch: no listing today')
        return 0
    st = load(os.path.join(D, 'plan_state.json'), {})
    path = os.path.join(D, 'listwatch', today + '.json')
    log = load(path, {'date': today, 'ipos': {}})
    for w in W:
        L = log['ipos'].setdefault(w['name'], {'board': w['board'], 'price': w['price'], 'est': w['est'], 'pre': [], 'live': [], 'sent': [], 'peak_q': 0})
        w['L'] = L
    print('listwatch: %d listing today: %s' % (len(W), ', '.join(w['name'] for w in W)))
    if not DH_ID or not DH_TOK:
        print('listwatch: Dhan key not added -> pre-open part only')

    def once(key, w, text):
        if key in w['L']['sent']:
            return
        w['L']['sent'].append(key)
        send_all(st, text)

    while True:
        now = test_now or now_ist()
        t = hm(now)
        if t >= 1535 or (not test_now and time.time() > END_RUN):
            break
        # --- 09:05 listing-today card
        if t >= 905:
            for w in W:
                once('today', w, '%s\n📅 Lists today. GMP %s → expected about %s\n%s\nAction: place your SELL limit order at 09:00–09:30; pre-open cards follow at 09:20 and 09:38.' %
                     (card_head(w), inr(w['gmp']), inr(w['est']), band_rule(w)))
        # --- pre-open 09:00-09:46
        if 900 <= t <= 946:
            pre = nse_preopen()
            for w in W:
                sym = w['L'].get('sym')
                if not sym:
                    ww = words(w['name'])[:2]
                    sym = next((s for s, r in pre.items() if r.get('prev') and w['price'] and abs(r['prev'] - w['price']) < 0.01
                                and ww and ww[0][:4] in (s or '').lower()), None)
                    w['L']['sym'] = sym
                if sym and sym in pre:
                    r = dict(pre[sym]); r['at'] = now.strftime('%H:%M')
                    w['L']['pre'].append(r)
                for slot, label in ((920, 'Pre-open'), (938, 'Pre-open (last call)')):
                    if t >= slot and w['L']['pre']:
                        ratio, trend, act = preopen_view(w, w['L']['pre'])
                        r = w['L']['pre'][-1]
                        once('pre%d' % slot, w, '%s\n⏱ %s %s\nIndicative ₹%s (%s) · Buy %s vs Sell %s = %s×\nAction: <b>%s</b>' %
                             (card_head(w), label, r['at'], r.get('iep'), trend or '—', qty(r.get('buy')), qty(r.get('sell')),
                              '—' if ratio is None else round(ratio, 1), act))
                    elif t >= slot + 2 and not w['L']['pre']:
                        once('pre%d' % slot, w, '%s\n⏱ %s: NSE pre-open data not visible for this IPO.\nAction: <b>keep your usual plan — sell in pre-open</b>' % (card_head(w), label))
        # --- after listing (Dhan)
        if t >= 1000 and DH_ID and DH_TOK:
            for w in W:
                if not w['L'].get('scrip'):
                    sc = find_scrip(w['name'])
                    w['L']['scrip'] = list(sc) if sc else None
            sc = [tuple(w['L']['scrip']) for w in W if w['L'].get('scrip')]
            q = dhan_quote(sc)
            for w in W:
                s = w['L'].get('scrip')
                x = q.get(str(s[1])) if s else None
                if not x or not x.get('ltp'):
                    continue
                x['at'] = now.strftime('%H:%M')
                w['L']['live'].append(x)
                ltp, vwap, uc = x['ltp'], x.get('vwap'), x.get('uc')
                shares_off = (w['issue_cr'] * 1e7 / w['price']) if w.get('issue_cr') and w.get('price') else None
                turn = (x['vol'] / shares_off) if shares_off and x.get('vol') else None
                at_uc = uc and ltp >= uc - 0.001
                if t >= 1015:
                    if ltp and vwap and ltp > vwap and (turn is None or turn >= 0.25):
                        act = 'keep the shares you held back; exit if price closes a 5-min bar below VWAP %s' % inr(vwap)
                        w['L']['hold'] = True
                    else:
                        act = 'sell the rest now'
                    once('m15', w, '%s\n⏱ First 15 min · LTP %s · VWAP %s · open %s\nVolume %s%s\nAction: <b>%s</b>' %
                         (card_head(w), inr(ltp), inr(vwap), inr(x.get('open')), qty(x.get('vol')),
                          '' if turn is None else ' (%.0f%% of shares offered)' % (turn * 100), act))
                if at_uc:
                    w['L']['peak_q'] = max(w['L']['peak_q'], x.get('buy') or 0)
                    once('uc', w, '%s\n🚀 Upper circuit %s · buyers waiting %s vs sellers %s\nAction: <b>hold; I will tell you when the buyer queue weakens</b>' %
                         (card_head(w), inr(uc), qty(x.get('buy')), qty(x.get('sell'))))
                    if w['L']['peak_q'] and (x.get('buy') or 0) < 0.5 * w['L']['peak_q']:
                        once('ucq', w, '%s\n⚠️ Circuit buyer queue fell to %s (peak %s)\nAction: <b>sell now at %s</b>' %
                             (card_head(w), qty(x.get('buy')), qty(w['L']['peak_q']), inr(uc)))
                elif 'uc' in w['L']['sent'] and 'ucbreak' not in w['L']['sent']:
                    once('ucbreak', w, '%s\n🔓 Circuit broken · LTP %s\nAction: <b>sell the rest now</b>' % (card_head(w), inr(ltp)))
                if w['L'].get('hold') and vwap and ltp < vwap and 'vwap' not in w['L']['sent'] and t >= 1020:
                    last5 = [y for y in w['L']['live'][-5:] if y.get('vwap')]
                    if len(last5) >= 5 and all(y['ltp'] < y['vwap'] for y in last5):
                        once('vwap', w, '%s\n📉 Price below VWAP for 5 min · LTP %s · VWAP %s\nAction: <b>sell the rest now</b>' % (card_head(w), inr(ltp), inr(vwap)))
        # --- 15:20 summary
        if t >= 1520:
            for w in W:
                lv = w['L']['live'][-1] if w['L']['live'] else None
                pr = w['L']['pre'][-1] if w['L']['pre'] else None
                once('sum', w, '%s\n🧾 Day summary · pre-open ₹%s · open %s · high %s · now %s · volume %s\n%s' %
                     (card_head(w), (pr or {}).get('iep', '—'), inr((lv or {}).get('open')), inr((lv or {}).get('high')),
                      inr((lv or {}).get('ltp')), qty((lv or {}).get('vol')),
                      'Still at upper circuit → hold for tomorrow; a card will come at 09:15 if you hold.' if lv and lv.get('uc') and lv['ltp'] >= lv['uc'] - 0.001
                      else 'Action: <b>nothing pending</b>'))
        save(path, log)
        if test_now:
            break
        time.sleep(60 if 855 <= t <= 1535 else 120)
    save(path, log)
    if not test_now and hm(now_ist()) < 1530:
        print('handover')
        return 2          # workflow starts a fresh run
    return 0


if __name__ == '__main__':
    sys.exit(main())
