"""OFS money working -- the SAME method as the app's OFS section (IPO Desk prototype v3.19), so card and app agree.

Retail bid on day T+1, one bid per PAN, at the retail cut-off (before the cut-off is out: the floor price, marked est.):
  shares per PAN q   = retail max quantity from the notice, else floor(Rs 2,00,000 / bid price)
  money per PAN      = q x bid price (blocked on T+1, unallotted part comes back the same evening)
  allotment          = 100% if retail is not oversubscribed, else q / retail x (proportionate at cut-off)
  buy price          = bid price - retail discount (Rs or %, only when the seller gives one)
  sell price         = today's price x (1 + move); shares arrive on T+2 and are sold that day
Costs per PAN (editable in the app):
  OFS order Rs 20 + 18% GST (charged even if nothing is allotted) · STT 0.1% buy + 0.1% sell · stamp duty 0.015% buy ·
  exchange 0.00297% + SEBI 0.0001% each side, GST 18% on those · sell brokerage Rs 20 + GST · DP Rs 15.93 per sell
  interest (default 9% a year): all money 1 day, allotted money 3 days (T+1 to the sale money on T+3)
"""
import math

DEF = {'rate': 9.0, 'order': 20.0, 'sell_brk': 20.0, 'dp': 15.93, 'days_blk': 1, 'days_hold': 3}
LIMIT = 200000.0


def disc_amt(rec, bid):
    d = str(rec.get('rdisc') or '').strip()
    if not d:
        return 0.0
    if d.endswith('%'):
        try:
            return bid * float(d[:-1]) / 100
        except ValueError:
            return 0.0
    try:
        return float(d)
    except ValueError:
        return 0.0


def bid_price(rec):
    """(price, is_estimate)"""
    if rec.get('cut'):
        return float(rec['cut']), False
    return float(rec.get('floor') or 0), True


def per_pan(rec, x=1.0, move=0.0, price=None, bid=None, qty=None, cfg=None):
    c = dict(DEF)
    c.update(cfg or {})
    b = bid if bid is not None else bid_price(rec)[0]
    if not b:
        return None
    q = qty if qty is not None else int(rec.get('rq') or 0) or int(LIMIT // b)
    q = min(q, int(LIMIT // b))
    money = q * b
    ratio = 1.0 if not x or x <= 1 else 1.0 / x
    sh = q * ratio
    buy = b - disc_amt(rec, b)
    P = price if price is not None else (rec.get('ltp') or rec.get('last_close') or rec.get('prev'))
    if not P:
        return None
    sell = P * (1 + move / 100.0)
    gross = sh * (sell - buy)
    bv, sv = sh * buy, sh * sell
    gst = 0.18
    order = c['order'] * (1 + gst)
    stt = 0.001 * bv + 0.001 * sv
    stamp = 0.00015 * bv
    exch = (0.0000297 + 0.000001) * (bv + sv)
    sellc = (c['sell_brk'] * (1 + gst) + c['dp']) if sh >= 1 else 0.0
    charges = order + stt + stamp + exch * (1 + gst) + sellc
    interest = money * c['rate'] / 100 * c['days_blk'] / 365 + bv * c['rate'] / 100 * max(0, c['days_hold'] - c['days_blk']) / 365
    net = gross - charges - interest
    be = (buy + (charges + interest) / sh) if sh >= 1 else None
    return {'q': q, 'bid': b, 'buy': buy, 'money': money, 'ratio': ratio, 'sh': sh, 'sh_int': math.floor(sh), 'sell': sell,
            'gross': gross, 'charges': charges, 'interest': interest, 'net': net, 'be': be,
            'ret': net / money * 100 if money else None}


def x_guess(rec):
    """Retail x to plan with: live / final figure, else 1x (most retail books in 2026 were under 2x)."""
    v = rec.get('r_x')
    return float(v) if v else 1.0


def past_moves(all_recs, kind=None):
    """Finished OFS (optionally same seller kind): median
       d1    close the day after the retail day vs the retail cut-off (%)
       drift close the day after the retail day vs the retail-day close (%) -- what happens between bidding and selling
       fall  retail-day close vs the close before day T (%) -- how much of the discount the market takes away"""
    def med(a):
        a = sorted(a)
        n = len(a)
        return None if not n else (a[n // 2] if n % 2 else (a[n // 2 - 1] + a[n // 2]) / 2)
    L = [r for r in all_recs if r.get('d1') is not None and (kind is None or r.get('kind') == kind)]
    dr, fa = [], []
    for r in L:
        ref = r.get('cut') or r.get('floor')
        if r.get('t1c') and ref:
            dr.append(((1 + r['d1'] / 100) * ref / r['t1c'] - 1) * 100)
            if r.get('pre'):
                fa.append((r['t1c'] / r['pre'] - 1) * 100)
    return {'n': len(L), 'd1': med([r['d1'] for r in L]), 'd5': med([r['d5'] for r in L if r.get('d5') is not None]),
            'up': sum(1 for r in L if r['d1'] > 0), 'drift': med(dr), 'nd': len(dr), 'fall': med(fa)}


def action(rec, all_recs, demats, cfg=None):
    """Apply / Apply small / Skip with the reason.  Cautious case: today's price moved by the past median drift
    (retail-day close -> next-day close, same seller kind when 2+ cases, else all OFS; never better than 0%)."""
    x = x_guess(rec)
    pm = past_moves(all_recs, rec.get('kind'))
    if pm['nd'] < 2:
        pm = past_moves(all_recs)
    mv = pm['drift'] if pm['drift'] is not None else -2.0
    if rec.get('status') in ('upcoming', 't') and pm.get('fall') is not None:
        mv = ((1 + mv / 100) * (1 + pm['fall'] / 100) - 1) * 100   # before the retail day: the usual fall up to the retail day too
    mv = round(min(mv, 0.0), 2)
    base = per_pan(rec, x, 0.0, cfg=cfg)
    caut = per_pan(rec, x, mv, cfg=cfg)
    if not base or not caut:
        return 'No price', 'Price or floor not known yet', base, caut, mv
    P = rec.get('ltp') or rec.get('last_close') or rec.get('prev')
    d = (P - base['buy']) / P * 100 if P else 0
    if caut['net'] > 0:
        return 'Apply', 'Buy price %.1f%% below today\'s price; still in profit if it falls %.1f%% before you sell, as past OFS of this kind did (median)' % (d, -mv), base, caut, mv
    if base['net'] > 0:
        return 'Apply small', 'Profit only if today\'s price holds till the shares come; the usual %.1f%% fall (past median) wipes it out' % -mv, base, caut, mv
    return 'Skip', 'Buy price is not below today\'s price after costs', base, caut, mv
