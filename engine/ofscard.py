"""WishCo IPO Desk -- Telegram OFS card (owner 9 Dec 2026: "full OFS section + how the message comes on Telegram").

Sent by the IPO Desk bot (same chats as the IPO planning cards).  One picture per OFS with six parts:
  1 header: company, seller, status, floor, retail cut-off, today's price, discount
  2 dates: T (non-retail) · T+1 (retail, red) · shares in demat (T+2) · sale money back
  3 our plan on N demats (default 28, /ofsdemat N): money, allotment, gross, charges, interest, net - three sell prices
  4 matrix: net for N demats by retail subscription x price move
  5 size, subscription and past OFS (median move the day after, same seller type)
  6 action: Apply / Apply small / Skip with the reason, break-even sell price
When (IST, quiet 21:00-08:00; a waiting card goes at the first run after 08:00, only the newest one):
  new OFS notice (at once) · day T from 19:00 "Retail bids tomorrow" (cut-off when out) · day T+1 from 08:30 "Retail bids today" ·
  day T+1 from 15:45 a short text "retail window closed - shares come on T+2"
Commands (owner, through plancard.py which reads the bot's messages): /ofs · /ofs name · /ofsdemat 28
"""
import os, sys, html, datetime, tempfile
sys.path.insert(0, os.path.dirname(__file__))
from common import now_ist, load, save
import cards
import alerts as A
import ofscalc as C

D = os.path.join(os.path.dirname(__file__), '..', 'data')
STATE = os.path.join(D, 'ofs_state.json')
PLAN = os.path.join(D, 'plan_state.json')
PROTO = 'https://claude.ai/artifact/CrSNTDYTQAu52ESGY68Me2'
QUIET = (21, 8)
MO = 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()


def esc(s):
    return html.escape(str(s if s is not None else ''))


def pday(s):
    try:
        return datetime.date.fromisoformat(str(s)[:10])
    except Exception:
        return None


def dm(d):
    return '%d %s' % (d.day, MO[d.month - 1]) if d else 'NA'


def nw(d, n=1):
    while d and n > 0:
        d += datetime.timedelta(days=1)
        if d.weekday() < 5:
            n -= 1
    return d


def rs(v, dec=0):
    if v is None:
        return '—'
    neg = v < 0
    v = abs(v)
    s = ('%.' + str(dec) + 'f') % v
    w, _, f = s.partition('.')
    if len(w) > 3:
        h, t = w[:-3], w[-3:]
        h = ''.join(c + (',' if (len(h) - i - 1) % 2 == 0 and i < len(h) - 1 else '') for i, c in enumerate(h))
        w = h + ',' + t
    return ('−' if neg else '') + '₹' + w + ('.' + f if f else '')


def px(v):
    return '—' if v is None else rs(v, 2)


def pct(v):
    return '—' if v is None else ('%+.1f%%' % v)


CSS = """*{box-sizing:border-box}body{margin:0;background:#0e1621;font-family:'Segoe UI',Roboto,'Noto Sans',Arial,sans-serif;padding:10px}
.card{width:400px;background:#fff;border-radius:14px;overflow:hidden;color:#1d2433;position:relative}
.wm{position:absolute;left:0;right:0;top:44%;text-align:center;font-size:96px;font-weight:700;color:rgba(19,32,63,.045);transform:rotate(-24deg)}
.hd{background:#3C3489;color:#fff;padding:10px 12px;display:flex;justify-content:space-between;align-items:center;gap:8px}
.est{border:1px solid #CECBF6;color:#EEEDFE;font-size:11px;padding:1px 6px;border-radius:5px;white-space:nowrap}
.sec{padding:8px 10px;border-top:1px solid #e3e6ec}
.st{font-size:15px;font-weight:600;color:#3C3489;margin-bottom:6px;display:flex;align-items:center}
.sn{display:inline-flex;align-items:center;justify-content:center;width:19px;height:19px;font-size:11px;font-weight:700;color:#fff;background:#534AB7;border-radius:50%;margin-right:6px;flex:0 0 auto}
.pill{display:inline-block;font-size:13.5px;padding:2px 8px;border-radius:20px;margin:3px 4px 0 0;background:#EEEDFE;color:#3C3489}
.pr{background:#E24B4A;color:#fff;font-weight:700}.pg{background:#1D9E75;color:#fff;font-weight:700}.po{background:#FAEEDA;color:#633806;font-weight:700}
.dt{display:grid;grid-template-columns:repeat(4,1fr);gap:4px}
.d{border-radius:7px;padding:4px 1px;text-align:center;background:#EEEDFE;color:#3C3489}
.d small{display:block;font-size:11.5px}.d b{font-size:14px}
.d.r{background:#E24B4A;color:#fff}.d.g{background:#1D9E75;color:#fff}.d.td{outline:2px solid #13203F;outline-offset:-2px}
table{width:100%;border-collapse:collapse;font-size:14px;table-layout:fixed}
th{font-weight:700;text-align:right;padding:5px 3px;font-size:13px;color:#3C3489}
td{text-align:right;padding:4px 3px;border-bottom:1px solid #eef0f3;white-space:nowrap}
td:first-child,th:first-child{text-align:left;color:#5F6B7D;white-space:normal;font-size:12.5px;line-height:1.2}
tr.n td{background:#EAF3DE;color:#27500A;font-weight:700}tr.n td.l{background:#FCEBEB;color:#A32D2D}
.c{color:#A32D2D}
.mx td{text-align:center;font-weight:700;font-size:13px;border:2px solid #fff;border-radius:6px}
.mx td:first-child{text-align:left;font-weight:600;color:#5F6B7D;background:#fff}
.g1{background:#EAF3DE;color:#27500A}.g0{background:#FCEBEB;color:#791F1F}.me{outline:2px solid #3C3489;outline-offset:-2px}
.kv{display:grid;grid-template-columns:1fr 1fr;gap:4px}
.kv div{background:#F4F3FE;border-radius:7px;padding:4px 7px}.kv small{display:block;font-size:11.5px;color:#5F6B7D}.kv b{font-size:14px}
.act{margin:2px 0 0;border-radius:10px;padding:8px 10px;color:#fff;font-size:13.5px;line-height:1.35}
.act b{font-size:17px;display:block}
.ft{padding:8px 10px;font-size:11px;color:#5F6B7D;line-height:1.35;border-top:1px solid #e3e6ec}"""


def card_page(r, all_recs, demats, event, now):
    P = r.get('ltp') or r.get('last_close') or r.get('prev')
    bid, est = C.bid_price(r)
    x = C.x_guess(r)
    act, why, base, caut, mv = C.action(r, all_recs, demats)
    T, T1 = pday(r.get('T')), pday(r.get('T1'))
    t2 = nw(T1) if T1 else None
    t3 = nw(t2) if t2 else None
    today = now.date()
    stl = {'upcoming': ('Upcoming', 'po'), 't': ('Non-retail bids today', 'po'), 't1': ('Retail bids TODAY', 'pr'), 'done': ('Closed', '')}[r.get('status', 'done')]
    disc = ((P - base['buy']) / P * 100) if (P and base) else None
    dates = ''.join('<div class="d%s%s"><small>%s</small><b>%s</b></div>' % (c, ' td' if d == today else '', l, dm(d)) for l, d, c in (
        ('T · non-retail', T, ''), ('T+1 · retail', T1, ' r'), ('In demat', t2, ''), ('Money back', t3, ' g')))
    head = ('<div class="hd"><div><div style="font-size:19px;font-weight:700;line-height:1.2">%s</div>'
            '<div style="font-size:12.5px;color:#CECBF6">%s · %s · data %s</div></div><span class="est">ESTIMATE</span></div>' % (
                esc(r.get('company')), esc(' · '.join(x for x in (r.get('nse') or r.get('zscrip') or r.get('bse'), r.get('exch')) if x)), esc(r.get('seller') or 'seller NA'), now.strftime('%d %b %H:%M')))
    pills = ('<span class="pill %s">%s</span><span class="pill">Floor %s</span><span class="pill">%s %s</span>'
             '<span class="pill">Today %s</span><span class="pill %s">%s</span>' % (
                 stl[1], stl[0], px(r.get('floor')), 'Retail cut-off' if not est else 'Cut-off est.', px(bid), px(P),
                 'pg' if (disc or 0) >= 3 else 'po', ('Buy %.1f%% below today' % disc) if disc is not None else 'Discount —'))
    if r.get('rdisc'):
        pills += '<span class="pill pg">Retail discount %s</span>' % esc(r['rdisc'] if str(r['rdisc']).endswith('%') else '₹' + str(r['rdisc']))
    # part 3: three sell prices at the planning x
    sc = [('Price holds', 0.0), ('Past pattern %s' % pct(mv), mv), ('Falls %.1f%%' % (5 - mv), mv - 5)]
    W = [C.per_pan(r, x, m) for _, m in sc]
    def tr(l, f, cls=''):
        return '<tr class="%s"><td>%s</td>%s</tr>' % (cls, l, ''.join('<td%s>%s</td>' % (' class="l"' if cls == 'n' and w and w['net'] < 0 else '', f(w) if w else '—') for w in W))
    tbl = ('<table><colgroup><col style="width:34%%"><col><col><col></colgroup><tr><th></th>%s</tr>' % ''.join('<th>%s</th>' % esc(l) for l, _ in sc) +
           tr('Shares / PAN (bid)', lambda w: '%d' % w['q']) + tr('Money / PAN', lambda w: rs(w['money'])) +
           tr('%d PANs block' % demats, lambda w: rs(w['money'] * demats)) +
           tr('Allotment (retail %sx)' % ('%.2f' % x if r.get('r_x') else '1'), lambda w: '%d%%' % round(w['ratio'] * 100)) +
           tr('Shares, all PANs', lambda w: '%d' % round(w['sh'] * demats)) + tr('Buy price', lambda w: px(w['buy'])) + tr('Sell price', lambda w: px(w['sell'])) +
           tr('Gross', lambda w: rs(w['gross'] * demats)) + tr('Charges', lambda w: '<span class="c">%s</span>' % rs(-w['charges'] * demats)) +
           tr('Interest %g%%' % C.DEF['rate'], lambda w: '<span class="c">%s</span>' % rs(-w['interest'] * demats)) +
           tr('Net, %d PANs' % demats, lambda w: rs(w['net'] * demats), 'n') + tr('Net / PAN', lambda w: rs(w['net'])) +
           tr('Return on money', lambda w: '%.2f%%' % w['ret']) + '</table>')
    # part 4 matrix
    xs, mvs = [1, 1.5, 2, 3, 5], [2, 0, -2, -5]
    mx = '<table class="mx"><tr><td>Retail x \\ price</td>%s</tr>' % ''.join('<td>%s</td>' % pct(m) for m in mvs)
    for xx in xs:
        cells = ''
        for m in mvs:
            w = C.per_pan(r, xx, m)
            v = w['net'] * demats if w else None
            me = abs(xx - (x if x >= 1 else 1)) < 0.26 and m == 0
            cells += '<td class="%s%s">%s</td>' % ('g1' if (v or 0) > 0 else 'g0', ' me' if me else '', '—' if v is None else rs(v))
        mx += '<tr><td>%sx</td>%s</tr>' % (('%g' % xx), cells)
    mx += '</table>'
    pm, pa = C.past_moves(all_recs, r.get('kind')), C.past_moves(all_recs)
    kv = [('Offer size', ('₹%s Cr' % format(r['size_cr'], ',')) if r.get('size_cr') else '—'),
          ('Retail max qty', str(r.get('rq')) if r.get('rq') else 'from ₹2 lakh'),
          ('Non-retail x', ('%.2fx' % r['nr_x']) if r.get('nr_x') else 'NA'), ('Retail x', ('%.2fx' % r['r_x']) if r.get('r_x') else 'NA'),
          ('Past %s OFS: price day before T → retail day' % (r.get('kind') or ''), pct(pm['fall']) + (' (%d OFS)' % pm['nd']) if pm['nd'] else 'no data'),
          ('Retail day → day after (sell day)', pct(pm['drift']) if pm['nd'] else 'no data'),
          ('Day after vs cut-off', '%s (%d OFS, %d up)' % (pct(pm['d1']), pm['n'], pm['up']) if pm['n'] else 'no data'),
          ('All past OFS: same 3', '%s · %s · %s' % (pct(pa['fall']), pct(pa['drift']), pct(pa['d1'])) if pa['n'] else 'no data')]
    kvh = '<div class="kv">%s</div>' % ''.join('<div><small>%s</small><b>%s</b></div>' % (esc(a), esc(b)) for a, b in kv)
    col = {'Apply': '#1D9E75', 'Apply small': '#BA7517', 'Skip': '#A32D2D'}.get(act, '#5F6B7D')
    actbox = '<div class="act" style="background:%s"><b>%s</b>%s%s</div>' % (
        col, esc(act), esc(why), ('<br>Break-even sell price %s per share' % px(caut['be'] if caut else None)) if caut and caut.get('be') else '')
    note = r.get('dates_note') or r.get('note')
    return ('<!doctype html><html><head><meta charset="utf-8"><style>%s</style></head><body><div class="card"><div class="wm">WishCo</div>' % CSS + head +
            '<div class="sec" style="border-top:0;padding-top:6px"><span class="sn" style="display:inline-flex;background:#FAC775;color:#412402">1</span>%s</div>' % pills +
            '<div class="sec"><div class="st"><span class="sn">2</span>Dates%s</div><div class="dt">%s</div></div>' % (
                ' <small style="font-weight:400;color:#A32D2D;font-size:11.5px;margin-left:6px">expected</small>' if r.get('dates_note') else '', dates) +
            '<div class="sec"><div class="st"><span class="sn">3</span>Our plan · %d demat accounts · retail</div>%s</div>' % (demats, tbl) +
            '<div class="sec"><div class="st"><span class="sn">4</span>Net for %d PANs · retail x by price move vs today</div>%s</div>' % (demats, mx) +
            '<div class="sec"><div class="st"><span class="sn">5</span>Size, subscription, past OFS</div>%s</div>' % kvh +
            '<div class="sec"><div class="st"><span class="sn">6</span>Action</div>%s</div>' % actbox +
            '<div class="ft">%sBid at the retail cut-off on T+1 (up to ₹2 lakh per PAN). Allotment proportionate if retail is oversubscribed. '
            'Sell on the day shares reach the demat (T+2). Charges: OFS order ₹20+GST, STT 0.1%% buy + sell, stamp 0.015%%, exchange, SEBI, GST, sell ₹20+GST, DP ₹15.93. '
            'Interest %g%% a year: money 1 day, allotted money 3 days. Not investment advice.</div></div></body></html>' % (
                (esc(note) + '. ') if note else '', C.DEF['rate']))


def caption(r, demats, event):
    x = C.x_guess(r)
    act, why, base, caut, mv = C.action(r, load(os.path.join(D, 'ofs.json'), {}).get('ofs', []), demats)
    T1 = pday(r.get('T1'))
    return '<b>%s OFS</b> · %s\nRetail day <b>%s</b> · %s · %d PANs net %s (price same)' % (
        esc(r.get('company')), esc(event), dm(T1), esc(act), demats, rs(base['net'] * demats) if base else '—')


def kb():
    return [[{'text': '📱 Open OFS in the app', 'url': PROTO}]]


def send(r, all_recs, demats, event, now, chats):
    page = card_page(r, all_recs, demats, event, now)
    png = os.path.join(tempfile.mkdtemp(), 'ofs.png')
    cap = caption(r, demats, event)
    ok = False
    for chat in chats:
        if cards.render(page, png) and A.tg_photo(chat, png, cap, kb()):
            ok = True
        else:
            ok = A.send(chat, cap, kb(), parse='HTML') or ok
    return ok


def state():
    st = load(STATE, {})
    pl = load(PLAN, {})
    st.setdefault('demats', pl.get('forms', 28))
    st.setdefault('sent', {})
    st['chats'] = pl.get('chats') or ([pl['owner']] if pl.get('owner') else [])
    if (pl.get('desks') or {}).get('ofs'):   # OFS channel (owner 9 Dec 2026: separate channel per desk)
        st['chats'] = [pl['desks']['ofs']]
    return st


def on_command(chat, cmd, arg, now):
    """Called by plancard.py for /ofs and /ofsdemat (it owns the bot's message queue)."""
    st = state()
    data = load(os.path.join(D, 'ofs.json'), {})
    L = data.get('ofs', [])
    if cmd == '/ofsdemat':
        if arg.isdigit() and 1 <= int(arg) <= 500:
            st['demats'] = int(arg)
            save(STATE, {k: v for k, v in st.items() if k != 'chats'})
            A.send(chat, 'OFS cards now work on %d demat accounts.' % st['demats'])
        else:
            A.send(chat, 'Use /ofsdemat 28 (number of demat accounts / PANs for OFS retail bids). Now: %d.' % st['demats'])
        return
    k = A.key(arg) if arg else ''
    if k:
        hits = [r for r in L if k[:5] in A.key(r.get('company')) or k == A.key(r.get('nse') or '')]
        hits = sorted(hits, key=lambda r: r.get('T') or '', reverse=True)[:1]
    else:
        hits = [r for r in L if r.get('status') in ('upcoming', 't', 't1')]
    if not hits:
        last = sorted([r for r in L if r.get('T')], key=lambda r: r['T'], reverse=True)[:6]
        A.send(chat, '<b>No OFS open or coming now.</b>\nLast OFS:\n' + '\n'.join(
            '• %s · retail %s · floor %s · cut-off %s' % (esc(r.get('company')), dm(pday(r.get('T1'))), px(r.get('floor')), px(r.get('cut'))) for r in last) +
            '\n\n/ofs name — card of one OFS · /ofsdemat %d' % st['demats'], parse='HTML')
        return
    for r in hits[:4]:
        send(r, L, st['demats'], 'On request', now, [chat])


def due(r, now):
    T, T1 = pday(r.get('T')), pday(r.get('T1'))
    if not T:
        return []
    today, t = now.date(), now.strftime('%H:%M')
    if today > (T1 or T):
        return []
    out = [(r['id'] + '|new', 'New OFS notice')]
    if T1 and today == T and t >= '19:00':
        out.append((r['id'] + '|eve', 'Retail bids tomorrow'))
    if T1 and today == T1 and t >= '08:30':
        out.append((r['id'] + '|t1', 'Retail bids today'))
    if r.get('rdisc_found'):   # seller's notice gives retail a discount (owner 9 Dec 2026)
        d = str(r['rdisc'])
        out.append((r['id'] + '|disc', 'Retail discount %s found' % (d if d.endswith('%') else '₹' + d)))
    if T1 and today == T1 and t >= '15:45':
        out.append((r['id'] + '|closed', 'closed'))
    return out


def main():
    if not A.TOKEN:
        print('ofscard: TELEGRAM_BOT_TOKEN not set — nothing sent')
        return
    now = now_ist()
    st = state()
    if not st['chats']:
        print('ofscard: no chat yet')
        return
    if st.get('paused') or load(PLAN, {}).get('paused'):
        print('ofscard: paused')
        return
    h = now.hour
    if h >= QUIET[0] or h < QUIET[1]:
        print('ofscard: quiet hours')
        return
    L = load(os.path.join(D, 'ofs.json'), {}).get('ofs', [])
    for r in L:
        D_ = due(r, now)
        todo = [(k, e) for k, e in D_ if k not in st['sent']]
        if not todo:
            continue
        k, e = todo[-1]          # only the newest event; older ones are marked sent
        for kk, _ in todo:
            st['sent'][kk] = now.isoformat()
        if e == 'closed':
            T1 = pday(r.get('T1'))
            for chat in st['chats']:
                A.send(chat, '<b>%s OFS</b> · retail window closed.\nAllotment comes this evening; shares reach the demat on <b>%s</b> — sell plan: see the card above.' % (
                    esc(r.get('company')), dm(nw(T1))), parse='HTML')
        else:
            send(r, L, st['demats'], e, now, st['chats'])
        print('ofscard: sent', k)
    cut = (now - datetime.timedelta(days=90)).isoformat()
    st['sent'] = {k: v for k, v in st['sent'].items() if v >= cut}
    save(STATE, {k: v for k, v in st.items() if k != 'chats'})


if __name__ == '__main__':
    main()
