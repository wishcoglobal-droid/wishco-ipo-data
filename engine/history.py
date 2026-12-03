"""WishCo IPO Desk -- closed-IPO history and market adjustment (owner 3 Dec 2026).

Owner: grey-market and unauthorised applications are changing; plan with what subscription is NOW, watch how much
money comes in now versus before, and let the chance figures re-adjust by themselves.

* record(): on close day from 17:45 (or the days after) the IPO's final figures are read from its IPO Premium page
  and added to data/ipo_history.json (final applications x per category, shares x, Rs bid, forms, GMP % at close).
* trend(): for Mainboard and SME, compares the last 10 closed IPOs with the 10 before them, and works out the
  market adjustment = median(actual applications x / formula x) over the last 10, per category (limited 0.25 - 4).
  plancard.work() multiplies the formula by this adjustment, so chances follow the market as it is now.
"""
import os, math, statistics, datetime
from common import load, save

D = os.path.join(os.path.dirname(__file__), '..', 'data')
HIST = os.path.join(D, 'ipo_history.json')
N = 10


def _pred(board, k, gp, issue):
    import plancard as PC
    if board == 'SME':
        return PC.sme_x(gp or 0, 0 if k == 'r' else 1)
    a, b1, b2, c = PC.COEF[k]
    return math.exp(a + b1 * (gp or 0) + b2 * max((gp or 0) - 5, 0) + c * math.log(issue)) if issue else None


def record(ipos, now):
    import plancard as PC
    H = load(HIST, {'ipos': []})
    have = {(PC.A.key(h['name'])[:8], h['close']) for h in H['ipos']}
    added = 0
    for i in ipos.get('ipos', []):
        c = PC.A.key(i['name'])
        C = PC.pdate(i.get('close'))
        if not C or (c[:8], C.isoformat()) in have or not i.get('url'):
            continue
        if not (C < now.date() or (C == now.date() and PC.tod(now) >= '17:45')):
            continue
        if (now.date() - C).days > 6:
            continue
        det = PC.parse_detail(i['url'])
        apps, sub = det.get('apps') or {}, det.get('sub') or {}
        if not apps and not sub:
            continue
        P = i.get('high') or i.get('low')
        gp = ((i['gmp'] - P) / P * 100) if (i.get('gmp') is not None and P) else None
        H['ipos'].append({'name': PC.A.short_name(i['name']), 'board': i.get('board') or 'Mainboard', 'close': C.isoformat(),
                          'issue': (i.get('det') or {}).get('issue_cr'), 'gp': round(gp, 2) if gp is not None else None,
                          'totx': (sub.get('t') or (None, None, None))[2],
                          'x': {'q': (sub.get('q') or (None, None, None))[2], 'b': (apps.get('b') or (None, None, None))[2],
                                's': (apps.get('s') or (None, None, None))[2], 'r': (apps.get('r') or (None, None, None))[2]},
                          'bid': (det.get('bid') or (None, None, None))[1],
                          'forms': {k: (apps.get(k) or (None, None))[1] for k in 'rsb'}, 'src': 'IPO Premium at close ' + now.strftime('%d %b %H:%M')})
        have.add((c[:8], C.isoformat()))
        added += 1
    if added:
        H['ipos'].sort(key=lambda h: h['close'])
        save(HIST, H)
    return added


def trend():
    """{'Mainboard': {...}, 'SME': {...}} with adjustment per category and before/now medians."""
    H = load(HIST, {'ipos': []})['ipos']
    out = {}
    for board in ('Mainboard', 'SME'):
        L = sorted([h for h in H if h.get('board') == board], key=lambda h: h['close'])
        now_, before = L[-N:], L[-2 * N:-N]
        adj = {}
        for k in 'rsb':
            r = [h['x'][k] / p for h in now_ if (h.get('x') or {}).get(k) and (p := _pred(board, k, h.get('gp'), h.get('issue')))]
            adj[k] = max(0.25, min(4.0, statistics.median(r))) if len(r) >= 3 else 1.0
        med = lambda S, f: statistics.median(v) if (v := [f(h) for h in S if f(h)]) else None
        big = lambda h: h['bid'] if (h.get('bid') and (h.get('issue') or 0) < 20000) else None   # leave out giant issues (Jio)
        out[board] = {'adj': adj, 'n_now': len(now_), 'n_before': len(before),
                      'from': now_[0]['close'] if now_ else None, 'to': now_[-1]['close'] if now_ else None,
                      'money_now': med(now_, big), 'money_before': med(before, big),
                      'forms_now': med(now_, lambda h: (h.get('forms') or {}).get('r')), 'forms_before': med(before, lambda h: (h.get('forms') or {}).get('r')),
                      'x_now': med(now_, lambda h: h.get('totx')), 'x_before': med(before, lambda h: h.get('totx'))}
    return out
