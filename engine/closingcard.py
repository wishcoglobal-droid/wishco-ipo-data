"""WishCo IPO Desk -- Telegram "Closing today · Live subscription" card (owner 5 Dec 2026, TEST).

One picture for all IPOs closing on a day, built from data/closing.json (engine/closing.py):
market money by category, then per IPO: big name, GMP (two sources), subscription, and a table of
every category -- shares x, forms x, our N forms ₹, chance, net profit/loss with ▲/▼ since the
last card, % a year -- plus the ★ category's gross − expenses − interest line.

LIVE (owner 5 Dec 2026 20:40): on a closing day the card goes out at 09:30 11:00 13:00 14:30 15:45 17:30
(a slot is sent only within 60 min after its time; /pause stops it), and on the /closing command.
`python engine/closingcard.py --sample` sends one TEST card for the next closing day.
"""
import os, sys, html, tempfile, datetime
import alerts as A
import cards
from common import load, save, now_ist

D = os.path.join(os.path.dirname(__file__), '..', 'data')
STATE = os.path.join(D, 'closing_card_state.json')
ORDER = ['b', 's', 'r']
LAB = {'b': 'B-HNI', 's': 'S-HNI', 'r': 'Retail'}


def esc(s):
    return html.escape(str(s if s is not None else ''))


def nn(v):
    if v is None:
        return '—'
    neg, s = v < 0, str(int(round(abs(v))))
    if len(s) > 3:
        head, tail, parts = s[:-3], s[-3:], []
        while len(head) > 2:
            parts.insert(0, head[-2:]); head = head[:-2]
        s = ','.join(([head] if head else []) + parts + [tail])
    return ('−' if neg else '') + s


def cr(v, dec=2):
    return '—' if v is None else '₹{:,.{d}f} Cr'.format(v, d=dec)


def xs(v):
    return '—' if v is None else '%.2fx' % v


def xc(v):
    return '' if v is None else 'lo' if v < 1 else 'md' if v < 3 else 'hi'


def dmy(s):
    try:
        d = datetime.date.fromisoformat(s)
        return '%d %s' % (d.day, d.strftime('%b'))
    except Exception:
        return '—'


CSS = """*{box-sizing:border-box}body{margin:0;background:#0e1621;font-family:'Segoe UI',Roboto,'Noto Sans',Arial,sans-serif;padding:10px}
.card{width:400px;background:#fff;border-radius:14px;overflow:hidden;color:#2C2C2A;position:relative}
.wm{position:absolute;left:0;right:0;top:40%;text-align:center;font-size:96px;font-weight:700;color:rgba(24,95,165,.05);transform:rotate(-24deg)}
.hd{background:#185FA5;color:#fff;padding:9px 12px;display:flex;justify-content:space-between;align-items:center}
.est{border:1px solid #F7C1C1;color:#FCEBEB;font-size:11px;padding:1px 6px;border-radius:5px}
.mm{display:grid;grid-template-columns:repeat(4,1fr);gap:4px;padding:7px 8px 6px}
.mm div{background:#EEEDFE;color:#3C3489;border-radius:7px;text-align:center;padding:3px 1px;font-size:12px;font-weight:700;white-space:nowrap}
.mm small{display:block;font-size:9.5px;font-weight:400}
.mt{padding:0 9px 6px;font-size:11px;color:#3C3489;display:flex;justify-content:space-between}
.ip{border-top:6px solid #E6F1FB;padding:7px 8px 6px}
.r1{display:flex;justify-content:space-between;align-items:center;font-size:20px;font-weight:700;color:#0C447C;gap:6px}
.tg{font-size:10.5px;padding:0 5px;border-radius:4px;margin-left:4px;background:#E6F1FB;color:#185FA5;vertical-align:middle}
.p{font-size:11.5px;font-weight:700;padding:2px 6px;border-radius:6px;color:#fff;white-space:nowrap}.cl{background:#E24B4A}.rf{background:#1D9E75}
.r2{display:flex;align-items:center;gap:5px;margin-top:4px;font-size:11px;color:#5F5E5A;flex-wrap:wrap}
.gp{font-size:14px;font-weight:700;padding:2px 8px;border-radius:7px}.gm{background:#EF9F27;color:#fff}.gm0{background:#FAC775;color:#633806}
.sb{font-size:12px;font-weight:700;padding:2px 6px;border-radius:6px;background:#EAF3DE;color:#27500A}
.bd{font-size:12px;font-weight:700;padding:2px 6px;border-radius:6px;background:#EEEDFE;color:#3C3489}
.g2{font-size:10.5px;color:#5F5E5A;margin-top:3px}.g2 .bad{color:#A32D2D;font-weight:700}
table{width:100%;border-collapse:collapse;font-size:11.5px;margin-top:5px}
th{font-size:9.5px;font-weight:400;color:#5F5E5A;text-align:right;padding:2px 2px;border-bottom:1px solid #E6F1FB;line-height:1.15}
th:first-child,td:first-child{text-align:left}
td{padding:4px 2px;text-align:right;border-bottom:1px solid #F1EFE8;white-space:nowrap}
td:first-child{font-weight:700;color:#185FA5}
th.our,td.our{background:#FFF8EC}
.x{font-weight:700;border-radius:4px;padding:0 3px}.x.lo{background:#FCEBEB;color:#A32D2D}.x.md{background:#FAEEDA;color:#854F0B}.x.hi{background:#EAF3DE;color:#3B6D11}
.nt{font-weight:700;color:#3B6D11}.ls{font-weight:700;color:#A32D2D}
.d{font-size:9.5px;font-weight:700;display:block;line-height:1.1}.d.up{color:#3B6D11}.d.dn{color:#A32D2D}.d.eq{color:#888780}
tr.best td{background:#EAF3DE}tr.best td.our{background:#DDEFCB}.star{color:#EF9F27}
.bk{margin-top:5px;border-radius:7px;background:#F7F9FC;padding:4px 7px;font-size:11px;color:#444441;line-height:1.45}
.bk b{color:#0C447C}.bk .m{color:#A32D2D}.bk .g{color:#3B6D11}
.nod{font-size:11px;color:#A32D2D;margin-top:4px}
.ft{font-size:10px;color:#5F5E5A;padding:5px 9px;background:#F7F9FC;line-height:1.4}"""


def block(o, F, prev):
    cats = [(k, o['cats'][k]) for k in ORDER if k in o['cats']]
    have = [c for c in cats if c[1].get('net') is not None]
    best = max(have, key=lambda c: c[1]['net'])[0] if have else None
    pv = (prev or {}).get('net') or {}
    rows = ''
    for k, c in cats:
        lab = 'Individual' if (o['sme'] and k == 'r') else LAB[k]
        p, net = pv.get(k), c.get('net')
        d = ''
        if p is not None and net is not None:
            dn = net - p
            d = ('<span class="d %s">%s</span>' % (('up', '▲ ₹' + nn(dn)) if dn >= 1 else ('dn', '▼ ₹' + nn(-dn)) if dn <= -1 else ('eq', '=')))
        rows += ('<tr class="%s"><td>%s%s</td><td><span class="x %s">%s</span></td><td><span class="x %s">%s</span></td>'
                 '<td class="our">₹%s</td><td class="our">%s</td><td class="our"><span class="%s">₹%s</span>%s</td><td class="our">%s</td></tr>') % (
            'best' if k == best else '', lab, ' <span class="star">★</span>' if k == best else '', xc(c.get('x')), xs(c.get('x')),
            xc(c.get('fx')), xs(c.get('fx')), nn(c.get('inv')), ('1 in %.1f' % c['chance']) if c.get('chance') else '—',
            'nt' if (net or 0) >= 0 else 'ls', nn(net), d, ('%d%%' % round(c['ann'])) if c.get('ann') is not None else '—')
    g, gp = o.get('gmp'), o.get('gp') or 0
    if o.get('gmp2') is not None:
        diff = abs(o['gmp2'] - (g or 0)) / max(abs(g or 0), 1) * 100
        g2 = '<div class="g2">GMP check: %s ₹%s · %s ₹%s %s</div>' % (esc(o['gmp_src']), nn(g), esc(o['gmp2_src']), nn(o['gmp2']),
                                                                    '<span class="bad">⚠️ differ %d%%</span>' % round(diff) if diff > 10 else '✓ match')
    else:
        g2 = '<div class="g2">GMP: %s only</div>' % esc(o['gmp_src'])
    bk = ''
    if best:
        c = o['cats'][best]
        lab = 'Individual' if (o['sme'] and best == 'r') else LAB[best]
        bk = ('<div class="bk"><b>★ %s:</b> gross <span class="g">₹%s</span> − expenses <span class="m">₹%s</span> − interest <span class="m">₹%s</span> = <b>₹%s</b>%s</div>' % (
            lab, nn(c['gross']), nn(c['chg']), nn(c['int']), nn(c['net']), (' · ▲▼ vs %s' % esc(prev.get('when'))) if prev and prev.get('when') else ''))
    nm = esc(o['short'])
    return ('<div class="ip"><div class="r1"><span style="font-size:%dpx">%s<span class="tg">%s</span></span><span><span class="p cl">Close %s</span> <span class="p rf">Refund %s</span></span></div>'
            '<div class="r2"><span class="gp %s">GMP ₹%s · %.1f%%</span><span class="sb">%s</span><span class="bd">%s bid</span><span>QIB %s</span></div>%s%s'
            '<table><tr><th>Category</th><th>Shares</th><th>Forms</th><th class="our">Our %d forms</th><th class="our">Chance</th><th class="our">Net P/L</th><th class="our">a year</th></tr>%s</table>%s</div>') % (
        20 if len(o['short']) <= 18 else 17 if len(o['short']) <= 24 else 15, nm, 'SME' if o['sme'] else 'MB', dmy(o['close']), dmy(o['refund']), 'gm' if gp >= 10 else 'gm0', nn(g), gp,
        xs(o.get('x')), cr(o.get('bid_cr')), xs(o.get('qib_x')), g2, '' if o.get('ok') else '<div class="nod">Subscription not out yet</div>',
        F, rows, bk)


def page(data, day, now, prevs, label):
    L = [o for o in data['ipos'] if o['close'] == day]
    F = data['forms']
    mm = [('QIB', sum(o.get('qib_bid') or 0 for o in L))] + [(LAB[k], sum((o['cats'].get(k) or {}).get('bid_cr') or 0 for o in L)) for k in ('b', 's', 'r')]
    tot = sum(o.get('bid_cr') or 0 for o in L)
    forms = sum(o.get('total_apps') or 0 for o in L)
    d = datetime.date.fromisoformat(day)
    head = '%s · %d IPO%s' % ('Closing today' if d == now.date() else 'Closing ' + d.strftime('%a ') + dmy(day), len(L), '' if len(L) == 1 else 's')
    return ('<!doctype html><html><head><meta charset="utf-8"><style>%s</style></head><body><div class="card"><div class="wm">WishCo</div>' % CSS +
            '<div class="hd"><div><div style="font-size:17px;font-weight:700">%s</div><div style="font-size:11.5px;color:#E6F1FB">%s · data %s · WishCo IPO Desk</div></div><span class="est">%s</span></div>' % (
                esc(head), now.strftime('%d %b %H:%M'), esc(data['updated'][-10:-4]), esc(label)) +
            '<div class="mm">%s</div>' % ''.join('<div><small>%s</small>%s</div>' % (l, cr(v, 0)) for l, v in mm) +
            '<div class="mt"><span>Market money bid %s%s</span><span>by category</span></div>' % (cr(tot), (' · %s forms' % nn(forms)) if forms else '') +
            ''.join(block(o, F, prevs.get(o['name'])) for o in L) +
            '<div class="ft">Our %d forms in each category shown side by side (one PAN can apply in one category only) · Chance = app estimate for the final day · '
            'Net = gross − expenses − interest %g%% · ★ most net profit · ▲▼ change since the last card · Shares/Forms x: red under 1 · amber 1–3 · green 3+ · not investment advice</div>'
            '</div></body></html>' % (F, data['rate'])), L


SLOTS = ['09:30', '11:00', '13:00', '14:30', '15:45', '17:30']


def send_next(now):
    """/closing: card for today's closing IPOs, else for the next closing day.  True if sent."""
    data = load(os.path.join(D, 'closing.json'), {})
    today = now.date().isoformat()
    days = sorted({o['close'] for o in data.get('ipos', []) if o['close'] >= today})
    if not days:
        return False
    return send_day(days[0])


def timed():
    now = now_ist()
    ps = load(os.path.join(D, 'plan_state.json'), {})
    if ps.get('paused'):
        print('closingcard: paused')
        return
    data = load(os.path.join(D, 'closing.json'), {})
    today = now.date().isoformat()
    if not any(o['close'] == today for o in data.get('ipos', [])):
        return
    t = now.strftime('%H:%M')
    due = [s for s in SLOTS if s <= t]
    if not due:
        return
    s = due[-1]
    h, m = map(int, s.split(':'))
    if (now.hour * 60 + now.minute) - (h * 60 + m) > 60:
        return
    st = load(STATE, {})
    key = today + '|' + s
    if key in st.get('sent', []):
        return
    if send_day(today, label='LIVE ' + s):
        st = load(STATE, {})
        st['sent'] = (st.get('sent', []) + [key])[-40:]
        save(STATE, st)


def send_day(day, label='ESTIMATE', test=False):
    data = load(os.path.join(D, 'closing.json'), {})
    if not data.get('ipos'):
        print('closingcard: no closing.json yet')
        return False
    now = now_ist()
    st = load(STATE, {})
    ps = load(os.path.join(D, 'plan_state.json'), {})
    chats = ps.get('chats') or ([ps['owner']] if ps.get('owner') else [])
    if (ps.get('desks') or {}).get('ipo'):   # IPO channel (owner 9 Dec 2026)
        chats = [ps['desks']['ipo']]
    last = st.get('last', {})
    prevs = {}
    for o in data['ipos']:
        if o['close'] != day:
            continue
        l = last.get(o['name'])
        if l:
            prevs[o['name']] = l
        elif o.get('prev'):   # first card: compare with about an hour ago
            p = o['prev']
            prevs[o['name']] = {'net': p.get('net'), 'when': datetime.datetime.fromisoformat(p['t']).strftime('%d %b %H:%M')}
    html_page, L = page(data, day, now, prevs, label)
    if not L:
        print('closingcard: no IPO closes on', day)
        return False
    png = os.path.join(tempfile.mkdtemp(), 'closing.png')
    plan = ps.get('plan', 'b')
    net = sum(((o['cats'].get(plan) or o['cats'].get('r') or {}).get('net') or 0) for o in L)
    cap = '<b>%s · Live subscription</b> · %d IPO%s · %s %d forms net ₹%s' % (
        'Closing today' if day == now.date().isoformat() else 'Closing ' + dmy(day), len(L), '' if len(L) == 1 else 's',
        {'b': 'B-HNI', 's': 'S-HNI', 'r': 'Retail'}.get(plan, 'B-HNI'), data['forms'], nn(net))
    if test:
        cap = '🧪 TEST sample — ' + cap
    kb = [[{'text': '📊 Live page (updates every 2 min)', 'url': 'https://test.wishco-ipo-desk.pages.dev/closing.html'}]]
    ok = False
    for chat in chats:
        if cards.render(html_page, png) and A.tg_photo(chat, png, cap, kb):
            ok = True
    if ok:
        when = now.strftime('%d %b %H:%M')
        for o in L:
            last[o['name']] = {'net': {k: v.get('net') for k, v in o['cats'].items()}, 'when': when}
        st['last'] = last
        save(STATE, st)
    print('closingcard: sent' if ok else 'closingcard: NOT sent', day, len(L), 'IPOs')
    return ok


if __name__ == '__main__':
    if '--sample' in sys.argv:
        data = load(os.path.join(D, 'closing.json'), {})
        today = now_ist().date().isoformat()
        days = sorted({o['close'] for o in data.get('ipos', []) if o['close'] >= today})
        if days:
            send_day(days[0], label='TEST', test=True)
    elif A.TOKEN:
        timed()
