"""WishCo IPO Desk -- Closing-day live subscription data (TEST prototype, owner 5 Dec 2026).

Every data run writes data/closing.json for all open IPOs:
  live subscription per category (shares x, forms applied/seats, ₹ bid), market money,
  GMP from IPO Premium + a second source (IPO Guru) with times,
  our N forms in every category: chance (app model), gross, expenses, interest, net, % a year,
  change since about an hour ago (data/closing_hist.json).
Read by the self-updating prototype page.  Sends nothing to Telegram.
"""
import os, re, datetime
import plancard as PC
from common import get, load, save, now_ist, stamp

D = PC.D


def slug(name):
    s = re.sub(r'\((india)\)', '', name.lower())
    s = re.sub(r'\b(limited|ltd)\b\.?', '', s).replace('&', ' ')
    return re.sub(r'[^a-z0-9]+', '-', s).strip('-')


def gmp_ipoguru(name, sme):
    """Second GMP source.  Returns (premium ₹, time text) or (None, None)."""
    base = slug(name)
    for u in (['%s-sme-ipo' % base] if sme else []) + ['%s-ipo' % base]:
        try:
            page = get('https://www.ipoguru.in/ipo-gmp/' + u, timeout=15)
        except Exception:
            continue
        txt = re.sub(r'<[^>]+>', ' ', page)
        txt = re.sub(r'\s+', ' ', txt)
        m = re.search(r'As of ([^,]{3,30},\s*[\d:]+\s*[AP]M(?: IST)?),\s*[^.]{0,80}?GMP is (?:₹|&#8377;|Rs\.?)\s*(-?[\d,.]+)', txt)
        if m:
            return float(m.group(2).replace(',', '')), m.group(1)
        m = re.search(r'GMP is (?:₹|&#8377;|Rs\.?)\s*(-?[\d,.]+)', txt)
        if m:
            return float(m.group(1).replace(',', '')), None
    return None, None


def main():
    now = now_ist()
    ipos = load(os.path.join(D, 'ipos.json'), {})
    st = load(os.path.join(D, 'plan_state.json'), {})
    st = {'forms': st.get('forms', 28), 'rate': st.get('rate', 9.0), 'plan': st.get('plan', 'b')}
    hist = load(os.path.join(D, 'closing_hist.json'), {})
    out = []
    for i in ipos.get('ipos', []):
        if i.get('status') != 'open' or not i.get('url'):
            continue
        det = PC.parse_detail(i['url'])
        w = PC.work(i, det, st, now)
        P = w['P']
        g2, g2t = gmp_ipoguru(i['name'], w['sme'])
        dem, apps, sub = det.get('dem') or {}, det.get('apps') or {}, det.get('sub') or {}
        cats = {}
        for c in w['cats']:
            k = c['k']
            a = apps.get(k) or (None, None, None)
            cats[k] = {'lab': c['lab'], 'x': (sub.get(k) or (None, None, None))[2], 'seats': a[0], 'applied': a[1], 'fx': a[2],
                       'bid_cr': (dem.get(k) or (None, None))[1], 'inv': c['inv'], 'ea': c['ea'],
                       'chance': (st['forms'] / c['ea']) if c['ea'] else None, 'gross': c['gross'], 'chg': c['chg'],
                       'int': c['int'], 'net': c['loan'], 'ann': c['ann_loan'], 'amt': c['amt']}
        key = PC.A.key(i['name'])
        H = hist.setdefault(key, [])
        snap = {'t': now.isoformat(timespec='minutes'), 'gmp': w['gmp'], 'net': {k: v['net'] for k, v in cats.items()},
                'chance': {k: v['chance'] for k, v in cats.items()}}
        # compare with the newest snapshot at least 55 minutes old (else the oldest one)
        old = [h for h in H if (now - datetime.datetime.fromisoformat(h['t'])).total_seconds() >= 3300]
        prev = old[-1] if old else (H[0] if H else None)
        H.append(snap)
        del H[:-60]
        t = dem.get('t') or (None, None)
        out.append({'name': i['name'], 'short': PC.A.short_name(i['name']), 'board': i.get('board'), 'sme': w['sme'],
                    'open': i.get('open'), 'close': i.get('close'), 'refund': PC.iso(w['dates']['refund']), 'listing': PC.iso(w['dates']['listing']),
                    'price': P, 'gmp': w['gmp'], 'gp': w['gp'], 'gmp_src': 'IPO Premium', 'gmp_t': ipos.get('updated'),
                    'gmp2': g2, 'gmp2_src': 'IPO Guru' if g2 is not None else None, 'gmp2_t': g2t,
                    'x': (sub.get('t') or (None, None, None))[2], 'qib_x': (sub.get('q') or (None, None, None))[2],
                    'qib_bid': (dem.get('q') or (None, None))[1], 'off_cr': t[0], 'bid_cr': t[1], 'total_apps': det.get('total_apps'),
                    'issue_cr': (i.get('det') or {}).get('issue_cr'), 'ok': bool(sub or apps), 'cats': cats, 'prev': prev,
                    'url': i['url']})
    for k in list(hist):
        if k not in {PC.A.key(o['name']) for o in out}:
            del hist[k]
    out.sort(key=lambda o: (o['close'] or '', o['name']))
    save(os.path.join(D, 'closing.json'), {'updated': stamp(), 'updated_iso': now.isoformat(timespec='minutes'),
                                           'ipo_list_updated': ipos.get('updated'), 'forms': st['forms'], 'rate': st['rate'], 'plan': st['plan'], 'ipos': out})
    save(os.path.join(D, 'closing_hist.json'), hist)
    print('closing: %d open IPOs written' % len(out))


if __name__ == '__main__':
    main()
