"""WishCo IPO Desk -- "IPO market today" overview card for Telegram (owner 3 Dec 2026).

One picture: count boxes (open, coming, DRHP filed 30 days, money bid) · Market money by category ·
Refund calendar with money coming back · Open now IPOs · Coming IPOs.  Every IPO row highlights
Close (red), Refund (green), GMP (orange), Issue (blue), OFS (purple; 100% OFS red); also market value and
subscription.  No black colour (owner).  Figures read at send time (IPO Premium detail pages, ipos.json,
filings.json).  Called from plancard.py (/market command, sample, daily 09:00 once the owner says yes).
"""
import os, re, html, datetime, tempfile
import plancard as PC
import alerts as A
import cards
from common import load

D = PC.D


def esc(s):
    return html.escape(str(s if s is not None else ''))


def crs(v):
    if v is None:
        return '—'
    return '₹%s Cr' % (PC.nn(round(v)) if v >= 100 else ('%.1f' % v).rstrip('0').rstrip('.'))


def refund_of(i):
    L = PC.pdate((i.get('det') or {}).get('listing') or i.get('listing'))
    return PC.pdate(cards.refund_day(PC.iso(L))) if L else None


def gather(now):
    ipos = load(os.path.join(D, 'ipos.json'), {})
    L = [i for i in ipos.get('ipos', []) if i.get('status') in ('open', 'upcoming') and i.get('close')]
    rows = []
    for i in L:
        det = PC.parse_detail(i['url']) if i.get('url') else {}
        P = i.get('high') or i.get('low')
        g = i.get('gmp')
        post = det.get('post')
        rows.append({'i': i, 'name': A.short_name(i['name']), 'sme': i.get('board') == 'SME', 'open': PC.pdate(i.get('open')),
                     'close': PC.pdate(i.get('close')), 'refund': det.get('refund') or refund_of(i), 'gp': (g / P * 100) if (g is not None and P) else None,
                     'issue': (i.get('det') or {}).get('issue_cr'), 'ofs': (100 - det['fresh']) if det.get('fresh') is not None else None,
                     'mcap': (post * P / 1e7) if (post and P) else None, 'x': ((det.get('sub') or {}).get('t') or (None, None, None))[2],
                     'bid': (det.get('bid') or (None, None, None))[1], 'off': (det.get('bid') or (None, None, None))[0],
                     'dem': det.get('dem') or {}, 'apps': det.get('apps') or {}, 'st': i.get('status')})
    today = now.date()
    opn = sorted([r for r in rows if r['open'] and r['open'] <= today], key=lambda r: (r['close'], r['name']))
    com = sorted([r for r in rows if not (r['open'] and r['open'] <= today)], key=lambda r: (r['open'] or r['close'], r['name']))
    fil = load(os.path.join(D, 'filings.json'), {}).get('items', [])
    cut = (now - datetime.timedelta(days=30)).strftime('%Y-%m-%d')
    norm = lambda c: re.sub(r'\b(limited|ltd)\b\.?', '', str(c).lower()).strip()
    drhp = len({norm(f['company']) for f in fil if f.get('kind') == 'DRHP' and f.get('at', '') >= cut})
    rhp = len({norm(f['company']) for f in fil if f.get('kind') == 'RHP' and f.get('at', '') >= cut})
    return opn, com, drhp, rhp


CSS = """*{box-sizing:border-box}body{margin:0;background:#0e1621;font-family:'Segoe UI',Roboto,'Noto Sans',Arial,sans-serif;padding:10px}
.card{width:400px;background:#fff;border-radius:14px;overflow:hidden;color:#2C2C2A;position:relative}
.wm{position:absolute;left:0;right:0;top:40%;text-align:center;font-size:96px;font-weight:700;color:rgba(24,95,165,.05);transform:rotate(-24deg)}
.hd{background:#185FA5;color:#fff;padding:10px 12px;display:flex;justify-content:space-between;align-items:center}
.est{border:1px solid #F7C1C1;color:#FCEBEB;font-size:11px;padding:1px 6px;border-radius:5px}
.k4{display:grid;grid-template-columns:1fr 1fr;gap:6px;padding:8px}
.k{border-radius:10px;padding:7px 9px}.k small{display:block;font-size:12px}.k b{font-size:22px;font-weight:700}.k i{font-style:normal;font-size:11.5px;display:block}
.sec{padding:6px 8px 8px;border-top:1px solid #E6F1FB}
.t{font-size:13px;font-weight:700;margin-bottom:4px;display:flex;justify-content:space-between}.t span:last-child{font-weight:400;font-size:11.5px;color:#5F5E5A}
.mrow{display:grid;grid-template-columns:60px 1fr 92px 78px;align-items:center;gap:6px;font-size:13px;padding:3px 0;border-bottom:1px solid #F1EFE8}
.bar{height:10px;border-radius:5px;background:#EEEDFE;overflow:hidden}.bar i{display:block;height:100%;background:#7F77DD;border-radius:5px}
.mrow b{text-align:right;color:#3C3489}.mrow span.f{text-align:right;color:#5F5E5A;font-size:12px}
.rcg{display:grid;grid-template-columns:repeat(4,1fr);gap:4px}
.rcg div{background:#1D9E75;color:#E1F5EE;border-radius:8px;padding:4px 2px;text-align:center;font-size:11.5px;line-height:1.35}.rcg b{display:block;font-size:14px;color:#fff}
.sh{padding:6px 10px;font-size:13.5px;font-weight:700;color:#0C447C;background:#E6F1FB;display:flex;justify-content:space-between}
.r{padding:7px 9px;border-bottom:1px solid #E6F1FB}
.r1{display:flex;justify-content:space-between;align-items:center;font-size:14.5px;font-weight:700;gap:6px;color:#0C447C}
.dts{display:flex;gap:3px;flex:none}
.p{font-size:12px;font-weight:700;padding:2px 6px;border-radius:6px;white-space:nowrap;color:#fff}
.cl{background:#E24B4A}.rf{background:#1D9E75}.op{background:#378ADD}
.tg{font-size:10.5px;padding:0 5px;border-radius:4px;margin-left:4px;background:#E6F1FB;color:#185FA5}
.ch{display:grid;grid-template-columns:repeat(5,1fr);gap:3px;margin-top:5px}
.ch div{border-radius:6px;padding:3px 1px;text-align:center;font-size:12.5px;font-weight:700;background:#F1EFE8;color:#5F5E5A;white-space:nowrap}
.ch small{display:block;font-size:10px;font-weight:400}
.gm{background:#EF9F27!important;color:#fff!important}.gm0{background:#FAC775!important;color:#633806!important}
.is{background:#378ADD!important;color:#fff!important}.of{background:#7F77DD!important;color:#fff!important}.of100{background:#E24B4A!important;color:#fff!important}
.sb{background:#EAF3DE!important;color:#3B6D11!important}.sb0{background:#FCEBEB!important;color:#A32D2D!important}
.trow{display:grid;grid-template-columns:38px 1fr 1fr .8fr 1.25fr;gap:4px;font-size:12px;padding:3px 0;border-bottom:1px solid #F1EFE8;align-items:center}.trow b{color:#185FA5}.trow.th{font-size:10.5px;color:#5F5E5A}
.ft{font-size:11px;color:#5F5E5A;padding:6px 10px;background:#F7F9FC;line-height:1.45}"""


def row(r, coming):
    gp = r['gp']
    gm = '<div class="%s"><small>GMP</small>%s</div>' % ('gm' if (gp or 0) >= 10 else 'gm0', '—' if gp is None else '%.1f%%' % gp)
    of = '<div class="%s"><small>OFS</small>%s</div>' % ('of100' if r['ofs'] is not None and r['ofs'] >= 99.5 else 'of', '—' if r['ofs'] is None else '%d%%' % round(r['ofs']))
    last = ('<div><small>Anchor</small>%s</div>' % PC.dmy(r['open'] - datetime.timedelta(days=1)) if (coming and r['open'] and not r['sme']) else
            '<div><small>Anchor</small>—</div>' if coming else
            '<div class="%s"><small>Subscribed</small>%s</div>' % ('' if r['x'] is None else 'sb' if r['x'] >= 1 else 'sb0', 'day 1' if r['x'] is None else '%.2gx' % r['x'] if r['x'] < 10 else '%.1fx' % r['x']))
    dts = (('<span class="p op">%s</span><span class="p cl">Close %d</span><span class="p rf">Refund %s</span>' % (PC.dmy(r['open']), r['close'].day, r['refund'].day if r['refund'] else '—')) if coming else
           ('<span class="p cl">Close %s</span><span class="p rf">Refund %s</span>' % (PC.dmy(r['close']), PC.dmy(r['refund']))))
    return ('<div class="r"><div class="r1"><span>%s<span class="tg">%s</span></span><span class="dts">%s</span></div><div class="ch">%s'
            '<div class="is"><small>Issue</small>%s</div>%s<div><small>Mkt value</small>%s</div>%s</div></div>') % (
        esc(re.sub(r'\s*\(India\)', '', r['name'])[:22].rstrip(' &(')), 'SME' if r['sme'] else 'MB', dts, gm, crs(r['issue']), of, crs(r['mcap']), last)


def trend_html(T):
    def cmp(a, b, money=False):
        if a is None:
            return '—'
        v = crs(a) if money else (PC.nn(round(a)) if a >= 100 else '%.1fx' % a)
        if not b:
            return v
        ch = (a / b - 1) * 100
        col = '#3B6D11' if ch >= 0 else '#A32D2D'
        return '%s <span style="color:%s;font-size:11px">%s%d%%</span>' % (v, col, '▲' if ch >= 0 else '▼', abs(round(ch)))
    rows = ''
    for b, lab in (('Mainboard', 'MB'), ('SME', 'SME')):
        x = T.get(b)
        if not x:
            continue
        a = x['adj']
        rows += ('<div class="trow"><b>%s</b><span>%s</span><span>%s</span><span>%s</span><span>R %.2f · S %.2f · B %.2f</span></div>' % (
            lab, cmp(x['money_now'], x['money_before'], True), cmp(x['forms_now'], x['forms_before']), cmp(x['x_now'], x['x_before']), a['r'], a['s'], a['b']))
    if not rows:
        return ''
    return ('<div class="sec"><div class="t" style="color:#185FA5"><span>Market trend · last 10 closed vs earlier ones</span><span>median per IPO</span></div>'
            '<div class="trow th"><b></b><span>₹ bid</span><span>Retail forms</span><span>Total x</span><span>Forms vs formula</span></div>%s'
            '<div style="font-size:10.5px;color:#5F5E5A;margin-top:3px">Forms vs formula below 1 = fewer forms than usual → higher allotment chance; the cards use it already</div></div>' % rows)


def page(now):
    opn, com, drhp, rhp = gather(now)
    bid_known = [r for r in opn if r['bid']]
    tot = sum(r['bid'] for r in bid_known)
    cats = [('r', 'Retail'), ('b', 'B-HNI'), ('s', 'S-HNI'), ('q', 'QIB')]
    mm = {k: sum((r['dem'].get(k) or (0, 0))[1] or 0 for r in opn) for k, _ in cats}
    ff = {k: sum((r['apps'].get(k) or (0, 0, 0))[1] or 0 for r in opn) for k, _ in cats}
    top = max(mm.values() or [1]) or 1
    mrows = ''.join('<div class="mrow"><span>%s</span><span class="bar"><i style="width:%d%%"></i></span><b>%s</b><span class="f">%s</span></div>' % (
        lab, round(mm[k] / top * 100), crs(mm[k]) if mm[k] else '—', PC.nn(ff[k]) if ff[k] else '—') for k, lab in cats)
    # refund calendar: next 4 refund days of open + coming IPOs
    days = {}
    for r in opn + com:
        if r['refund']:
            days.setdefault(r['refund'], []).append(r)
    cal = ''
    for d in sorted(days)[:4]:
        L = days[d]
        closed = [r for r in L if r['close'] < now.date() or (r['close'] == now.date() and now.hour >= 17)]
        back = sum(max(0.0, (r['bid'] or 0) - (r['off'] or 0)) for r in L if r['bid'])
        note = ('≈ %s' % crs(back)) if back and all(r['open'] and r['open'] <= now.date() for r in L) else ('bidding' if any(r['open'] and r['open'] <= now.date() for r in L) else 'not open')
        cal += '<div>%s<b>%s</b>%d IPO%s<br>%s</div>' % (d.strftime('%a'), PC.dmy(d), len(L), '' if len(L) == 1 else 's', note)
    nmb = sum(1 for r in opn if not r['sme'])
    cmb = sum(1 for r in com if not r['sme'])
    return ('<!doctype html><html><head><meta charset="utf-8"><style>%s</style></head><body><div class="card"><div class="wm">WishCo</div>' % CSS +
            '<div class="hd"><div><div style="font-size:18px;font-weight:700">IPO market today</div><div style="font-size:12px;color:#E6F1FB">%s · WishCo IPO Desk</div></div><span class="est">ESTIMATE</span></div>' % now.strftime('%d %b %H:%M') +
            '<div class="k4"><div class="k" style="background:#EAF3DE;color:#27500A"><small>Open now</small><b>%d</b><i>%d Mainboard · %d SME</i></div>' % (len(opn), nmb, len(opn) - nmb) +
            '<div class="k" style="background:#E6F1FB;color:#0C447C"><small>Coming (dates fixed)</small><b>%d</b><i>%d Mainboard · %d SME</i></div>' % (len(com), cmb, len(com) - cmb) +
            '<div class="k" style="background:#FAEEDA;color:#633806"><small>DRHP filed · last 30 days</small><b>%d</b><i>RHP filed: %d</i></div>' % (drhp, rhp) +
            '<div class="k" style="background:#EEEDFE;color:#3C3489"><small>Money bid in open IPOs</small><b>%s</b><i>%d of %d counted</i></div></div>' % (crs(tot) if tot else '—', len(bid_known), len(opn)) +
            '<div class="sec"><div class="t" style="color:#3C3489"><span>Market money · open IPOs by category</span><span>₹ bid · forms</span></div>%s</div>' % mrows +
            trend_html(PC.market_trend()) +
            '<div class="sec"><div class="t" style="color:#0F6E56"><span>Refund calendar · money coming back</span><span></span></div><div class="rcg">%s</div></div>' % cal +
            '<div class="sh"><span>Open now · %d</span><span style="font-weight:400">by close date</span></div>%s' % (len(opn), ''.join(row(r, False) for r in opn)) +
            '<div class="sh"><span>Coming · %d</span><span style="font-weight:400">by open date</span></div>%s' % (len(com), ''.join(row(r, True) for r in com)) +
            '<div class="ft">Red: close date, 100% OFS, under 1x · Green: refund · Orange GMP: 10% or more · Blue: issue size · Purple: OFS · '
            'Mkt value = shares after issue × upper price · refund money ≈ bids − issue · — = not available yet · not investment advice</div>'
            '</div></body></html>'), opn, com, tot


def send(st, now, label='IPO market today'):
    html_page, opn, com, tot = page(now)
    png = os.path.join(tempfile.mkdtemp(), 'market.png')
    cap = '<b>%s</b> · %d open · %d coming · %s bid so far' % (esc(label), len(opn), len(com), crs(tot) if tot else '—')
    base = A.APP[A.APP_CH]
    kb = [[{'text': '📋 IPO list in app', 'web_app': {'url': base}}]]
    for chat in ([st['desks']['ipo']] if (st.get('desks') or {}).get('ipo') else st['chats']):
        if not (cards.render(html_page, png) and A.tg_photo(chat, png, cap, kb)):
            A.send(chat, cap, kb, parse='HTML')
