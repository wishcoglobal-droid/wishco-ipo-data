"""WishCo IPO Desk -- Telegram IPO planning card (owner 3 Dec 2026, doc 50).  Standard library + Pillow (crop).

One picture per IPO with six parts:
  1 header (name, board, forms, data time, GMP, price, Hold/Anchor lights)   2 dates (close in red)
  3 application and money for Retail / S-HNI / B-HNI on N forms (own money and borrowed money)
  4 subscription so far, by shares and by applications   5 Hold score + Anchor book rings   6 buttons
Every figure is worked out at send time from the latest data:
  data/ipos.json (IPO Premium list), the IPO's IPO Premium detail page (subscription, applications, seats,
  financials, fresh/OFS, dates) and data/anchors.json (Chittorgarh anchor table).

When cards go (owner said "Yes and live", 3 Dec 2026 06:16; quiet 21:00-08:00, waiting cards go at 08:00):
  new IPO once · anchor book in (from 19:00) · day before open 20:00 · open day 10:30 ·
  middle bidding days 17:30 · closing day every hour 10:00-16:00 and 16:45 ·
  GMP move 10%+ or net (borrowed money) turning negative: at once, max once an hour per IPO.
  SME: only when the best category still makes money after interest.  No planning card after close.
Telegram commands (owner only): /forms 28 · /plan bhni|shni|retail · /rate 9 · /ipo name · /pause · /resume · /help
"""
import json, os, re, sys, math, html, datetime, tempfile, urllib.parse
sys.path.insert(0, os.path.dirname(__file__))
from common import get, rows, num, now_ist, load, save
import cards
import alerts as A   # Telegram helpers (tg, tg_photo, send), app links, name keys

D = os.path.join(os.path.dirname(__file__), '..', 'data')
STATE = os.path.join(D, 'plan_state.json')
QUIET = (21, 8)
CLOSE_SLOTS = ['10:00', '11:00', '12:00', '13:00', '14:00', '15:00', '16:00', '16:45']
CATS = [('r', 'Retail', '#1D9E75'), ('s', 'S-HNI', '#7F77DD'), ('b', 'B-HNI', '#D85A30')]
MENU = [('market', 'IPO market today (one card)'), ('open', 'Planning cards of all open IPOs'), ('closing', 'IPOs closing today'),
        ('coming', 'Coming IPOs: dates, GMP, issue, OFS'), ('refunds', 'Refund calendar and money coming back'),
        ('ipo', 'Card of one IPO: /ipo name'), ('plan', 'My plan: /plan bhni | shni | retail'), ('forms', 'Number of applications: /forms 28'),
        ('rate', 'Bank interest % a year: /rate 9'), ('ofs', 'Exchange OFS cards: open / coming, /ofs name'), ('ofsdemat', 'OFS demat accounts: /ofsdemat 28'), ('desk', 'Channel per desk: /desk ofs @channel'), ('pause', 'Stop cards for now'), ('resume', 'Start cards again'), ('help', 'All commands and settings')]
PLAN_KEY = {'retail': 'r', 'individual': 'r', 'shni': 's', 's-hni': 's', 'bhni': 'b', 'b-hni': 'b'}

# allotment chance, mainboard (doc 03): ln(apps x) = a + b1*GMP% + b2*max(GMP%-5,0) + c*ln(issue cr), 74 IPOs
COEF = {'r': (3.519, 0.4965, -0.4671, -0.597), 's': (3.135, 0.7215, -0.6882, -0.508), 'b': (0.683, 0.8434, -0.8120, -0.423)}
# SME history (doc 22): GMP% at close -> median final Individual x, NII x
SME = [(0, 2.5, 3), (3, 4.5, 7.8), (7, 11, 18), (15, 25, 34), (25, 44, 70), (40, 90, 200), (75, 350, 540)]


# ---------------------------------------------------------------- small helpers
def esc(s):
    return html.escape(str(s if s is not None else ''))


def rs(v, dec=0):
    """Indian-comma rupees, exact."""
    if v is None:
        return '—'
    neg = v < 0
    v = abs(v)
    s = ('%.' + str(dec) + 'f') % v
    ip, _, fp = s.partition('.')
    if len(ip) > 3:
        head, tail = ip[:-3], ip[-3:]
        head = re.sub(r'(\d)(?=(\d\d)+$)', r'\1,', head)
        ip = head + ',' + tail
    return ('−' if neg else '') + '₹' + ip + ('.' + fp if fp else '')


def nn(v):
    return rs(v)[1:] if v is not None else '—'


def iso(d):
    return d.isoformat() if d else None


def pdate(s):
    try:
        return datetime.date.fromisoformat(str(s)[:10])
    except Exception:
        return None


def dmy(d):
    return '%d %s' % (d.day, d.strftime('%b')) if d else '—'


def next_work(d):
    d = d + datetime.timedelta(days=1)
    while d.weekday() >= 5:
        d += datetime.timedelta(days=1)
    return d


def quiet(t):
    a, b = QUIET
    return t.hour >= a or t.hour < b


def tod(t):
    return t.strftime('%H:%M')


# ---------------------------------------------------------------- IPO Premium detail page
def cached_get(url, fresh=240):
    """IPO Premium page, shared by all scripts of one data run (closing, plancard, marketcard):
    a copy younger than `fresh` seconds is reused, so the site is not asked twice (it answers 429).
    On a failed read an older copy (up to 1 hour) is used."""
    import hashlib, time
    d = os.path.join(os.environ.get('RUNNER_TEMP') or '/tmp', 'ipp_cache')
    os.makedirs(d, exist_ok=True)
    f = os.path.join(d, hashlib.md5(url.encode()).hexdigest() + '.html')
    age = time.time() - os.path.getmtime(f) if os.path.exists(f) else None
    if age is not None and age < fresh:
        return open(f, encoding='utf-8').read()
    try:
        time.sleep(1.2)
        page = get(url)
        open(f, 'w', encoding='utf-8').write(page)
        return page
    except Exception as e:
        print('plancard: detail read failed', url, e)
        if age is not None and age < 3600:
            return open(f, encoding='utf-8').read()
        return None


def parse_detail(url):
    out = {'sub': {}, 'apps': {}, 'seats': {}, 'fin': {}, 'kpi': {}, 'fresh': None, 'refund': None, 'total_apps': None, 'ok': False}
    page = cached_get(url)
    if page is None:
        return out
    R = rows(page)
    mode, fin_cols, kpi_cols = 'sub', None, None
    lab_sub = {'qib': 'q', 'qibs': 'q', 'hnis 10+': 'b', 'bhni': 'b', 'hnis 2+': 's', 'shni': 's', 'retail': 'r', 'individual': 'r', 'total': 't'}
    lab_app = [(r'10l\+', 'b'), (r'(2|3)-10l', 's'), (r'^(retail|individual)', 'r')]
    for r in R:
        first = html.unescape(r[0]).strip()
        low = first.lower()
        if 'application-wise' in low:
            mode = 'apps'
            continue
        if low.startswith('total applications') or 'subscription demand' in low:
            m = re.search(r'Total Applications:\s*([\d,]+)', first)
            if m:
                out['total_apps'] = num(m.group(1))
            mode = 'demand'
            continue
        if mode == 'sub' and low in lab_sub and len(r) >= 4 and '₹' not in html.unescape(' '.join(r)) and lab_sub[low] not in out['sub']:
            out['sub'][lab_sub[low]] = (num(r[1]), num(r[2]), num(r[3]))
            continue
        if mode == 'demand' and len(r) >= 3:
            dk = {'qibs': 'q', 'qib': 'q', 'hnis 10+': 'b', 'bhni': 'b', 'hnis 2+': 's', 'shni': 's', 'retail': 'r', 'individual': 'r', 'employees': 'e', 'total': 't'}.get(low)
            if dk and dk not in out.setdefault('dem', {}):
                out['dem'][dk] = (num(r[1]), num(r[2]))
                if dk == 't' and 'bid' not in out:
                    out['bid'] = (num(r[1]), num(r[2]), num(r[3]) if len(r) > 3 else None)
                continue
        if low.startswith('share holding post issue') and len(r) >= 2:
            out['post'] = num(re.sub(r'[^\d,.].*$', '', html.unescape(r[1]).strip()))
        if mode == 'apps' and len(r) >= 4:
            for rx, k in lab_app:
                if re.search(rx, low) and k not in out['apps']:
                    out['apps'][k] = (num(r[1]), num(r[2]), num(r[3]))
            continue
        if low in ('retail', 'individual', 'shni', 'bhni') and len(r) >= 5 and '₹' in html.unescape(r[3]):
            out['seats'][{'retail': 'r', 'individual': 'r', 'shni': 's', 'bhni': 'b'}[low]] = num(r[4])
        if low.endswith('period ended'):
            fin_cols = r[1:]
        elif fin_cols and low in ('total income', 'profit after tax', 'ebitda', 'net worth', 'total borrowing'):
            out['fin'][low] = dict(zip(fin_cols, [num(x) for x in r[1:]]))
        if low.endswith('kpi'):
            kpi_cols = r[1:]
        elif kpi_cols and low in ('roe', 'ronw', 'return on net worth'):
            out['kpi']['roe'] = dict(zip(kpi_cols, [num(x.rstrip('%')) for x in r[1:]]))
        elif low.startswith('p/e post'):
            out['kpi']['pe'] = num(r[1])
        elif re.match(r'promoter holding.*post', low):
            out['kpi']['prom'] = num(r[1].rstrip('%'))
        elif re.search(r'refund', low) and len(r) >= 2 and out['refund'] is None:
            for f in ('%a, %b %d, %Y', '%b %d, %Y', '%d-%b-%Y', '%d %b %Y', '%A, %B %d, %Y'):
                try:
                    out['refund'] = datetime.datetime.strptime(html.unescape(r[1]).strip(), f).date()
                    break
                except Exception:
                    pass
    txt = re.sub(r'<[^>]+>', ' ', page)
    tot = re.search(r'Total Issue Size\s*\|?\s*[\d,]+ shares \(aggregating up to &#8377;\s*([\d.,]+)\s*Cr|Total Issue Size[^₹]*₹\s*([\d.,]+)\s*Cr', txt)
    fr = re.search(r'Fresh Issue.{0,160}?([\d][\d.,]*)\s*Cr', txt, re.S)
    of = re.search(r'Offer for Sale.{0,160}?([\d][\d.,]*)\s*Cr', txt, re.S)
    fcr, ocr = (num(fr.group(1)) if fr else 0.0), (num(of.group(1)) if of else 0.0)
    if fcr or ocr:
        out['fresh'] = round(fcr / (fcr + ocr) * 100, 1)
    out['ok'] = bool(out['sub'] or out['seats'] or out['fin'])
    return out


# ---------------------------------------------------------------- scores (same rules as the app, Fundamentals.gs)
def hold_score(det):
    F = det['fin']
    years = lambda row: [v for k, v in sorted(((k, v) for k, v in (F.get(row) or {}).items() if k.lower().startswith('mar')),
                                              key=lambda kv: int(kv[0][-2:]))]
    rev, pat, nw, debt, ebitda = years('total income'), years('profit after tax'), years('net worth'), years('total borrowing'), years('ebitda')
    if min(len(rev), len(pat), len(nw), len(debt)) < 3:
        return None
    rev, pat, nw, debt = rev[-3:], pat[-3:], nw[-3:], debt[-3:]
    roe = det['kpi'].get('roe') or {}
    ro = next((v for k, v in sorted(roe.items(), key=lambda kv: -int(kv[0][-2:]) if kv[0][-2:].isdigit() else 0)
               if k.lower().startswith('mar') and v is not None), 0) or 0
    ebm = (ebitda[-1] / rev[-1] * 100) if ebitda and rev[-1] else 0
    cagr = (math.pow(rev[2] / rev[0], 0.5) - 1) * 100 if rev[0] > 0 and rev[2] > 0 else 0
    g = 2 + cagr / 5 if cagr <= 0 else 2 + 0.3 * cagr if cagr < 10 else 5 + 0.25 * (cagr - 10) if cagr < 18 else 7 + (cagr - 18) * 3 / 7 if cagr < 25 else 10
    base = 9 if ro >= 25 else 7 if ro >= 15 else 5 if ro >= 10 else 3 if ro >= 5 else 2 if ro >= 0 else 0
    pr = max(0, min(10, base - sum(1 for x in pat if x < 0) + (1 if ebm >= 20 else 0)))
    de = debt[2] / nw[2] if nw[2] else 9
    b = 10 if de < 0.1 else 8 if de < 0.5 else 6 if de < 1 else 4 if de < 2 else 3 if de < 3 else 2 if de < 4 else 1
    prof, rising = sum(1 for x in pat if x > 0), pat[0] < pat[1] < pat[2]
    tr = (10 if rising else 8) if prof == 3 else 5 if prof == 2 else 3 if prof == 1 else 0
    pe = det['kpi'].get('pe')
    v = 0 if not pe or pe <= 0 else 10 if pe < 15 else 8 if pe < 25 else 6 if pe < 40 else 4 if pe < 60 else 2 if pe < 100 else 1 if pe < 200 else 0
    f = det['fresh']
    fr = 1 if f is None else 5 if f >= 75 else 4 if f >= 50 else 3 if f >= 25 else 2 if f > 0 else 1
    p = det['kpi'].get('prom')
    pm = 3 if p is None else 5 if p >= 60 else 4 if p >= 40 else 3 if p >= 25 else 2 if p >= 10 else 1
    return round((max(0, min(10, g)) + pr + b + tr + v + fr + pm) / 60 * 100)


def anchor_score(a):
    if not a or not a.get('found') or a.get('partial') or a.get('n') is None:
        return None
    t, mf, n = a.get('tier') or 0, a.get('mf') or 0, a.get('n') or 0
    q = 19 if t >= 8 else 16 if t >= 5 else 12 if t >= 3 else 8 if t >= 1 else 4
    m = 20 if mf >= 60 else 16 if mf >= 45 else 12 if mf >= 30 else 8 if mf >= 15 else 4
    b = 18 if n >= 40 else 15 if n >= 20 else 12 if n >= 10 else 8 if n >= 5 else 5
    return min(100, q + m + b + 15 + (a.get('flags') or 0))


def ring_col(s, ofs100=False):
    if s is None:
        return '#B4B2A9'
    if s >= 70 and not ofs100:
        return '#639922'
    return '#EF9F27' if s >= 50 else '#E24B4A'


# ---------------------------------------------------------------- money
def charges(win, sell_px):
    sell = win * sell_px
    ex, sebi = sell * 0.0000297, sell * 0.000001
    return sell * 0.001 + 20 + 15.93 + ex + sebi + 0.18 * (20 + ex + sebi)


def sme_x(gp, col):
    gp = max(0.0, gp)
    for (g0, *a), (g1, *b) in zip(SME, SME[1:]):
        if gp <= g1:
            f = (gp - g0) / (g1 - g0)
            return math.exp(math.log(a[col]) + f * (math.log(b[col]) - math.log(a[col])))
    return SME[-1][1 + col]


_TR = None


def market_trend():
    global _TR
    if _TR is None:
        try:
            import history
            _TR = history.trend()
        except Exception as e:
            print('plancard: trend failed', e)
            _TR = {}
    return _TR


def work(i, det, st, now):
    """All card figures for one IPO."""
    P = i.get('high') or i.get('low')
    gmp = i.get('gmp')   # premium ₹ (ipos.py, 8 Dec 2026)
    gp = (gmp / P * 100) if (gmp is not None and P) else 0.0
    sme = i.get('board') == 'SME'
    mins = (i.get('det') or {}).get('mins') or {}
    issue = (i.get('det') or {}).get('issue_cr') or 0
    N, rate = st['forms'], st['rate'] / 100.0
    C, L = pdate(i.get('close')), pdate((i.get('det') or {}).get('listing') or i.get('listing'))
    R = det.get('refund') or (pdate(cards.refund_day(iso(L))) if L else None) or (C + datetime.timedelta(days=2) if C else None)
    S = next_work(L) if L else None
    d_ref = max(1, (R - C).days) if (R and C) else 2
    d_all = max(d_ref, (S - C).days) if (S and C) else d_ref + 2
    win_hni = (mins.get('s') or {}).get('shares')
    out = {'P': P, 'gmp': gmp, 'gp': gp, 'sme': sme, 'dates': {'open': pdate(i.get('open')), 'close': C, 'allot': pdate((i.get('det') or {}).get('allot')),
           'refund': R, 'listing': L}, 'd_ref': d_ref, 'd_all': d_all, 'cats': []}
    for k, lab, col in CATS:
        m = mins.get(k)
        if not m or not P:
            continue
        win = m['shares'] if k == 'r' else (win_hni or m['shares'])
        cur = (det['apps'].get(k) or (None, None, None))[2]
        if sme:
            pred = sme_x(gp, 0 if k == 'r' else 1)
        else:
            a, b1, b2, c = COEF[k]
            pred = math.exp(a + b1 * gp + b2 * max(gp - 5, 0) + c * math.log(issue)) if issue else None
        adj = ((market_trend().get('SME' if sme else 'Mainboard') or {}).get('adj') or {}).get(k, 1.0)
        if pred:
            pred *= adj   # market adjustment: how the last 10 closed IPOs compared with the formula
        x = max([v for v in (pred, cur) if v]) if (pred or cur) else None
        ch = min(1.0, 1.0 / x) if x else None
        amt = m['amount'] or m['shares'] * P
        inv = N * amt
        ea = N * ch if ch is not None else None
        g = gmp or 0
        gross = ea * win * g if ea is not None else None
        chg = ea * charges(win, P + g) if ea is not None else None
        own = gross - chg if gross is not None else None
        av = ea * win * P if ea is not None else 0
        capd = (inv - av) * d_ref + av * d_all
        intr = capd * rate / 365
        loan = own - intr if own is not None else None
        out['cats'].append({'k': k, 'lab': ('Individual' if (sme and k == 'r') else lab), 'col': col, 'sh': m['shares'], 'amt': amt,
                            'inv': inv, 'ea': ea, 'gross': gross, 'chg': chg, 'own': own, 'ann_own': own / capd * 365 * 100 if own is not None else None,
                            'int': intr, 'loan': loan, 'ann_loan': loan / capd * 365 * 100 if loan is not None else None, 'me': k == st['plan'], 'adj': adj})
    return out


# ---------------------------------------------------------------- picture
CSS = """*{box-sizing:border-box}body{margin:0;background:#0e1621;font-family:'Segoe UI',Roboto,'Noto Sans',Arial,sans-serif;padding:10px}
.card{width:400px;background:#fff;border-radius:14px;overflow:hidden;color:#1d2433;position:relative}
.wm{position:absolute;left:0;right:0;top:44%;text-align:center;font-size:96px;font-weight:700;color:rgba(19,32,63,.045);transform:rotate(-24deg);pointer-events:none}
.hd{background:#13203F;color:#fff;padding:10px 12px;display:flex;justify-content:space-between;align-items:center}
.est{border:1px solid #F09595;color:#F7C1C1;font-size:11px;padding:1px 6px;border-radius:5px}
.sec{padding:8px 10px;border-top:1px solid #e3e6ec}
.st{font-size:15px;font-weight:600;color:#0C447C;margin-bottom:6px;display:flex;align-items:center}
.sn{display:inline-flex;align-items:center;justify-content:center;width:19px;height:19px;font-size:11px;font-weight:700;color:#fff;background:#185FA5;border-radius:50%;margin-right:6px}
.pill{display:inline-block;font-size:13.5px;padding:2px 8px;border-radius:20px;margin:3px 4px 0 0;background:#EEF2FB;color:#0C447C}
.red{background:#E24B4A;color:#fff;font-weight:700}
.dt{display:grid;grid-template-columns:repeat(5,1fr);gap:4px}
.d{border-radius:7px;padding:4px 1px;text-align:center;background:#EEF2FB;color:#0C447C}
.d small{display:block;font-size:12px;color:#185FA5}.d b{font-size:14px}
.d.cl{background:#E24B4A;color:#fff}.d.cl small{color:#FCEBEB}
table{width:100%;border-collapse:collapse;font-size:14px;table-layout:fixed}
th{font-weight:700;text-align:right;padding:5px 3px;font-size:14px}
td{text-align:right;padding:5px 3px;border-bottom:1px solid #eef0f3;white-space:nowrap}
td:first-child,th:first-child{text-align:left;color:#5F6B7D;white-space:normal;font-size:12.5px;line-height:1.2}
.dot{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:3px}
th.me{background:#FFF1DF}td.me{background:#FFF8EE}
tr.gh td{background:#13203F;color:#fff;font-size:12.5px;font-weight:600;text-align:left;padding:3px 6px}
tr.own td{background:#EAF3DE;color:#27500A;font-weight:600}
tr.int td{background:#EEF2FB;color:#A32D2D}
tr.loan td{background:#EEF2FB;color:#0C447C;font-weight:600}
.c{color:#A32D2D}
.row{display:grid;grid-template-columns:repeat(5,1fr);gap:4px}
.t{border-radius:8px;padding:4px 2px;text-align:center;background:#F1EFE8;color:#5F5E5A}
.t .n{font-size:12px;font-weight:700}.t .s{font-size:14.5px;font-weight:700}.t .a{font-size:11px}
.t.g{background:#EAF3DE;color:#27500A}.t.y{background:#FAEEDA;color:#633806}.t.r{background:#FCEBEB;color:#791F1F}
.t.k{outline:2px solid #13203F;outline-offset:-2px}
.sl{font-size:12.5px;color:#5F6B7D;margin:5px 0 3px}
.bid{display:flex;justify-content:space-between;background:#EEF2FB;color:#0C447C;border-radius:8px;padding:6px 10px;margin-top:5px;font-size:14px}
.two{display:grid;grid-template-columns:1fr 1fr;gap:6px}
.sc{border-radius:10px;padding:8px;display:flex;gap:8px;align-items:center;background:#F4F7FC;border:1px solid #B5D4F4;color:#0C447C}
.ring{width:54px;height:54px;border-radius:50%;display:flex;align-items:center;justify-content:center;font-weight:700;font-size:17px;border:5px solid;background:#fff}
.sc .tt{font-size:15px;font-weight:700}.sc .v{font-size:12.5px;color:#185FA5}
.s6{background:#EAF3DE;border-top:2px solid #639922}.s6 .sn{background:#3B6D11}.s6 .st{color:#173404;margin:0}
.ft{font-size:11.5px;color:#5F6B7D;padding:6px 10px;line-height:1.45;background:#F7F8FA;border-top:1px solid #e3e6ec}"""


def xcls(x):
    return '' if x is None else 'g' if x >= 3 else 'y' if x >= 1 else 'r'


def x_txt(x):
    return '—' if x is None else ('%.2fx' % x)


def card_page(i, w, det, hs, asc, st, now, event):
    name = A.short_name(i['name'])
    ofs100 = det.get('fresh') == 0
    cats = w['cats']
    head = ''.join('<th class="%s"><span class="dot" style="background:%s"></span>%s%s</th>' % ('me' if c['me'] else '', c['col'], esc(c['lab']), ' ★' if c['me'] else '') for c in cats)
    def tr(label, f, cls='', me=True):
        return '<tr class="%s"><td>%s</td>%s</tr>' % (cls, label, ''.join('<td class="%s">%s</td>' % ('me' if (c['me'] and me and not cls) else '', f(c)) for c in cats))
    pct = lambda v: '—' if v is None else ('%.1f%%' % v if abs(v) < 100 else '%d%%' % round(v))
    neg = lambda v: '<span class="c">%s</span>' % rs(-v) if v is not None else '—'
    tbl = ('<table><colgroup><col style="width:%d%%">%s</colgroup><tr><th></th>%s</tr>' % (
        28, ''.join('<col>' for _ in cats), head) +
        tr('Shares / form', lambda c: nn(c['sh'])) + tr('Rate', lambda c: rs(w['P'])) + tr('Amount / form', lambda c: rs(c['amt'])) +
        tr('%d forms invest' % st['forms'], lambda c: rs(c['inv'])) + tr('Exp. allotments', lambda c: '—' if c['ea'] is None else '%.1f' % c['ea']) +
        tr('Gross return', lambda c: rs(c['gross'])) + tr('Charges', lambda c: neg(c['chg'])) +
        '<tr class="gh"><td colspan="%d">If own money is used</td></tr>' % (len(cats) + 1) +
        tr('Net return', lambda c: rs(c['own']), 'own') + tr('Annual return', lambda c: pct(c['ann_own']), 'own') +
        '<tr class="gh"><td colspan="%d">If borrowed money (bank, %g%% a year)</td></tr>' % (len(cats) + 1, st['rate']) +
        tr('Interest', lambda c: rs(-c['int']), 'int') + tr('Net return after interest', lambda c: rs(c['loan']), 'loan') +
        tr('Annual return after interest', lambda c: pct(c['ann_loan']), 'loan') + '</table>')
    sub, apps = det['sub'], det['apps']
    def tile(k, lab, val, key=False, extra=''):
        return '<div class="t %s%s"><div class="n">%s</div><div class="s">%s</div>%s</div>' % (xcls(val), ' k' if key else '', lab, x_txt(val), extra)
    ks = [('q', 'QIB'), ('b', 'B-HNI'), ('s', 'S-HNI'), ('r', 'Individual' if w['sme'] else 'Retail'), ('t', 'Total')]
    row1 = ''.join(tile(k, l, (sub.get(k) or (0, 0, None))[2], key=(k == 'q')) for k, l in ks)
    def apptile(k, l):
        if k == 'q':
            return tile(k, l, None)
        if k == 't':
            res = sum((apps.get(z) or (0,))[0] or 0 for z in 'bsr')
            got = det.get('total_apps') or sum((apps.get(z) or (0, 0))[1] or 0 for z in 'bsr')
            v = (got / res) if res and got else None
            return tile(k, l, v, extra='<div class="a">%s / %s</div>' % (nn(got), nn(res)) if res else '')
        a = apps.get(k)
        seats = (a[0] if a else None) or det['seats'].get(k)
        got = a[1] if a else None
        return tile(k, l, a[2] if a else None, key=True, extra='<div class="a">%s / %s</div>' % (nn(got), nn(seats)) if seats else '')
    row2 = ''.join(apptile(k, l) for k, l in ks)
    bids = (sub.get('t') or (None, None, None))
    bid = det.get('bid') or (None, None, None)
    crs = lambda v: ('₹%s Cr' % nn(round(v, 2) if v is not None else None) if v is not None and v >= 1000 else '₹%s Cr' % (('%.2f' % v).rstrip('0').rstrip('.'))) if v else '—'
    issue = (i.get('det') or {}).get('issue_cr')
    started = any(v and v[2] for v in sub.values())
    dd = w['dates']
    dates = ''.join('<div class="d%s"><small>%s</small><b>%s</b></div>' % (' cl' if k == 'close' else '', k.title(), dmy(dd.get(k))) for k in ('open', 'close', 'allot', 'refund', 'listing'))
    lights = '<span class="pill" style="background:#F4F7FC">Hold <span style="color:%s">●</span> Anchor <span style="color:%s">●</span></span>' % (ring_col(hs, ofs100), ring_col(asc))
    ring = lambda s, o=False: '<div class="ring" style="border-color:%s;color:%s">%s</div>' % (ring_col(s, o), '#1d2433' if s is not None else '#888780', s if s is not None else '—')
    gm = ('GMP %s · %.2f%%' % (rs(w['gmp']), w['gp'])) if w['gmp'] is not None else 'GMP —'
    me = next((c for c in cats if c['me']), None)
    opp_pill = ('<span class="pill" style="background:#1D9E75;color:#fff;font-weight:700">Opportunity · forms %d%% below usual</span>' % round((1 - me['adj']) * 100)
                if (me and me.get('adj', 1) <= 0.8 and w['gp'] >= 3) else '')
    fr = det.get('fresh')
    ofs_pill = ('<span class="pill red">100% OFS</span>' if ofs100 else
                '<span class="pill" style="background:#7F77DD;color:#fff;font-weight:700">Fresh %d%% · OFS %d%%</span>' % (round(fr), round(100 - fr)) if fr is not None else
                '<span class="pill" style="background:#EEEDFE;color:#534AB7">OFS —</span>')
    mc = (det.get('post') * w['P'] / 1e7) if (det.get('post') and w['P']) else None
    mcap_pill = '<span class="pill" style="background:#378ADD;color:#fff;font-weight:700">Mkt value %s</span>' % (('₹%s Cr' % nn(round(mc))) if mc else '—')
    band = rs(i.get('low')) + ('–' + rs(i.get('high'))[1:] if i.get('low') and i.get('high') and i['low'] != i['high'] else '')
    return ('<!doctype html><html><head><meta charset="utf-8"><style>%s</style></head><body><div class="card"><div class="wm">WishCo</div>' % CSS +
            '<div class="hd"><div style="display:flex;align-items:center"><span class="sn" style="background:#FAC775;color:#412402">1</span><div>'
            '<div style="font-size:19px;font-weight:700">%s</div><div style="font-size:12.5px;color:#B5D4F4">%s · %d applications · data %s</div></div></div>'
            '<span class="est">ESTIMATE</span></div>' % (esc(name), esc(i.get('board') or ''), st['forms'], now.strftime('%d %b %H:%M')) +
            '<div class="sec" style="border-top:0;padding-top:6px"><span class="pill" style="background:#FAEEDA;color:#633806">%s</span>'
            '<span class="pill">Price %s</span>%s%s%s%s</div>' % (gm, band, lights, ofs_pill, mcap_pill, opp_pill) +
            '<div class="sec"><div class="st"><span class="sn">2</span>Dates</div><div class="dt">%s</div></div>' % dates +
            '<div class="sec"><div class="st"><span class="sn">3</span>Application and money</div>%s</div>' % tbl +
            '<div class="sec"><div class="st"><span class="sn">4</span>Subscription so far</div><div class="sl">By shares</div><div class="row">%s</div>'
            '<div class="sl">By applications · forms got / seats</div><div class="row">%s</div>'
            '<div class="bid"><span>Bids %s for %s</span><b>%s</b></div></div>' % (
                row1, row2, crs(bid[1]) if started else '—', crs(bid[0] or issue),
                (x_txt(bid[2] if bid[2] is not None else bids[2]) if started else 'opens %s' % dmy(dd.get('open')))) +
            '<div class="sec"><div class="st"><span class="sn">5</span>Scores</div><div class="two">'
            '<div class="sc">%s<div><div class="tt">Hold score</div><div class="v">Fundamentals /100%s</div></div></div>'
            '<div class="sc">%s<div><div class="tt">Anchor book</div><div class="v">Anchors /100%s</div></div></div></div></div>' % (
                ring(hs, ofs100), '<br>100% OFS' if ofs100 else ('' if hs is not None else '<br>not out yet'),
                ring(asc), '' if asc is not None else '<br>not out yet') +
            '<div class="sec s6"><div class="st"><span class="sn">6</span>Buttons below · open inside Telegram</div></div>'
            '<div class="ft">Chance: app formula%s × market adjustment %s (last 10 closed IPOs) · charges: brokerage ₹20, DP ₹15.93, STT 0.1%%, exchange, SEBI, GST 18%% · interest %g%% a year: '
            'refund money %d days (close → refund), allotted money %d days (close → sale money back) · ★ my plan · not investment advice</div>'
            '</div></body></html>' % (' (SME history)' if w['sme'] else '', ' '.join('%s %.2f' % (c['lab'], c['adj']) for c in cats), st['rate'], w['d_ref'], w['d_all']))


# ---------------------------------------------------------------- Telegram
CALC_LIVE = True    # LIVE app v3.11.19 (3 Dec 2026 06:45) has the p=calc link


def buttons(i, ch=None):
    ch = ch or A.APP_CH
    base = A.APP[ch]
    c = A.key(i['name'])
    u = lambda p: base + '&ipo=' + urllib.parse.quote(c) + '&p=' + p
    calc = ch == 'test' or CALC_LIVE
    return [[{'text': '📊 Hold score', 'web_app': {'url': u('fh')}}, {'text': '⚓ Anchor book', 'web_app': {'url': u('an')}}],
            [{'text': '🧮 Calculator', 'web_app': {'url': u('calc' if calc else 'fr')}},
             {'text': '✏️ Change plan', 'web_app': {'url': u('calc' if calc else 'inv')}}]]


def send_card(st, i, event, now, anchors, ch=None):
    det = parse_detail(i['url']) if i.get('url') else {'sub': {}, 'apps': {}, 'seats': {}, 'fin': {}, 'kpi': {}, 'fresh': None, 'refund': None, 'total_apps': None}
    w = work(i, det, st, now)
    if not w['cats']:
        print('plancard: no figures for', i['name'])
        return None
    a = match_anchor(i, anchors)
    hs, asc = hold_score(det), anchor_score(a)
    best_loan = max([c['loan'] for c in w['cats'] if c['loan'] is not None] or [None]) if w['cats'] else None
    if w['sme'] and event != 'Sample' and (best_loan is None or best_loan <= 0):
        print('plancard: SME skipped (no money after interest)', i['name'])
        return w
    page = card_page(i, w, det, hs, asc, st, now, event)
    png = os.path.join(tempfile.mkdtemp(), 'plan.png')
    name = A.short_name(i['name'])
    me = next((c for c in w['cats'] if c['me']), w['cats'][-1])
    cap = '<b>%s</b> · %s\nCloses <b>%s</b> · %s %d forms: net %s own money, %s after interest' % (
        esc(name), esc(event), dmy(w['dates']['close']), esc(me['lab']), st['forms'], rs(me['own']), rs(me['loan']))
    for chat in desk_chats(st, 'ipo'):
        if not (cards.render(page, png) and A.tg_photo(chat, png, cap, buttons(i, ch))):
            A.send(chat, cap, buttons(i, ch), parse='HTML')
    return w


def desk_chats(st, desk):
    """Where a desk's cards go (owner 9 Dec 2026: one app, a separate Telegram channel per desk).
    Linked channel if set with /desk, else the owner's private chat(s)."""
    c = (st.get('desks') or {}).get(desk)
    return [c] if c else (st.get('chats') or [])


def link_desk(st, chat, desk, where):
    """/desk ipo|ofs|buyback [@channel | -100id]  — posted in the channel itself, or from the owner's chat with a channel name."""
    desk = {'bb': 'buyback', 'buybacks': 'buyback', 'ipos': 'ipo'}.get(desk, desk)
    if desk not in ('ipo', 'ofs', 'buyback', 'off'):
        A.send(chat, 'Use: /desk ipo · /desk ofs · /desk buyback  (post it inside the channel, or add @channelname).\n/desk off ofs = back to this chat.')
        return
    if desk == 'off':
        d = {'bb': 'buyback'}.get(where, where)
        (st.get('desks') or {}).pop(d, None)
        A.send(chat, 'The %s desk now comes to your private chat again.' % (d or '?').upper())
        return
    if desk == 'buyback':
        A.send(chat, 'Buyback cards come from @WishcoBuybackBot. Add that bot to the Buyback channel as admin and post /desk buyback in the channel.')
        return
    tgt = chat
    if where:
        g = A.tg('getChat', chat_id=where)
        if not g.get('ok'):
            A.send(chat, 'Cannot reach %s. Add the IPO Desk bot to that channel as admin (with "Post messages") and try again.' % where)
            return
        tgt = g['result']['id']
    st.setdefault('desks', {})[desk] = tgt
    ok = A.send(tgt, '✅ This channel now gets the WishCo %s Desk cards.' % {'ipo': 'IPO', 'ofs': 'OFS', 'buyback': 'Buyback'}[desk])
    if tgt != chat:
        A.send(chat, ('✅ %s Desk cards will go to %s.' if ok else '⚠️ Linked %s Desk to %s, but the test post failed — make the bot an admin there.') % (desk.upper(), where))


def match_anchor(i, anchors):
    c = A.key(i['name'])
    for v in (anchors.get('ipos') or {}).values():
        k = A.key(v.get('name'))
        if k == c or (k[:12] and c.startswith(k[:12])):
            return v
    return None


def commands(st, now, ipos, anchors):
    r = A.tg('getUpdates', offset=st.get('offset', 0), timeout=0, allowed_updates=['message', 'callback_query', 'channel_post'])
    if not r.get('ok'):
        print('getUpdates:', r.get('description'))
        return
    for u in r.get('result', []):
        st['offset'] = u['update_id'] + 1
        if 'callback_query' in u:
            A.tg('answerCallbackQuery', callback_query_id=u['callback_query']['id'])
            continue
        if 'channel_post' in u:   # only /desk is read in channels (the bot is there only if the owner made it admin)
            cp = u['channel_post']; t = (cp.get('text') or '').split()
            if t and t[0].split('@')[0].lower() == '/desk':
                link_desk(st, cp['chat']['id'], (t[1] if len(t) > 1 else '').lower(), '')
            continue
        m = u.get('message') or {}
        txt = (m.get('text') or '').strip()
        uid, chat = (m.get('from') or {}).get('id'), (m.get('chat') or {}).get('id')
        if not txt.startswith('/') or uid != st.get('owner'):
            continue
        p = txt.split()
        cmd, arg = p[0].split('@')[0].lower(), ' '.join(p[1:]).strip()
        if cmd == '/forms' and arg.isdigit() and 1 <= int(arg) <= 500:
            st['forms'] = int(arg)
            A.send(chat, 'Cards now work on %d applications.' % st['forms'])
        elif cmd == '/plan' and PLAN_KEY.get(arg.lower().replace(' ', '')):
            st['plan'] = PLAN_KEY[arg.lower().replace(' ', '')]
            A.send(chat, 'My plan category is now %s (★ on the card).' % dict((k, l) for k, l, _ in CATS)[st['plan']])
        elif cmd == '/rate' and re.fullmatch(r'\d+(\.\d+)?', arg or '') and 0 < float(arg) < 40:
            st['rate'] = float(arg)
            A.send(chat, 'Bank interest for the borrowed-money rows is now %g%% a year.' % st['rate'])
        elif cmd == '/market':
            import marketcard
            marketcard.send(st, now)
        elif cmd == '/closing':
            import closingcard   # owner 5 Dec 2026 LIVE: one live-subscription card for all IPOs closing
            if not closingcard.send_next(now):
                A.send(chat, 'No open IPO is closing in the next days.')
        elif cmd == '/open':
            L = [i for i in ipos.get('ipos', []) if i.get('status') == 'open' and
                 (cmd == '/open' or pdate(i.get('close')) == now.date())]
            L.sort(key=lambda i: (i.get('close') or '', i.get('name')))
            if not L:
                A.send(chat, 'No IPO %s.' % ('open now' if cmd == '/open' else 'closing today'))
            for i in L[:8]:
                send_card(st, i, 'Open now' if cmd == '/open' else 'Closing today', now, anchors)
        elif cmd in ('/coming', '/refunds'):
            import marketcard
            opn, com, _, _ = marketcard.gather(now)
            if cmd == '/coming':
                lines = ['<b>Coming IPOs · %d</b>' % len(com)]
                for r in com:
                    lines.append('<b>%s</b> (%s)\n🔵 Open %s · 🔴 Close %s · 🟢 Refund %s\n🟠 GMP %s · 🔷 Issue %s · 🟣 OFS %s · Mkt %s' % (
                        esc(r['name']), 'SME' if r['sme'] else 'MB', dmy(r['open']), dmy(r['close']), dmy(r['refund']),
                        '—' if r['gp'] is None else '%.1f%%' % r['gp'], marketcard.crs(r['issue']),
                        '—' if r['ofs'] is None else '%d%%' % round(r['ofs']), marketcard.crs(r['mcap'])))
            else:
                days = {}
                for r in opn + com:
                    if r['refund']:
                        days.setdefault(r['refund'], []).append(r)
                lines = ['<b>Refund calendar</b>']
                for d in sorted(days):
                    back = sum(max(0.0, (r['bid'] or 0) - (r['off'] or 0)) for r in days[d] if r['bid'])
                    lines.append('🟢 <b>%s %s</b> · %s%s' % (d.strftime('%a'), dmy(d), ', '.join(esc(r['name']) for r in days[d]),
                                                       (' · ≈ %s back' % marketcard.crs(back)) if back else ''))
            A.send(chat, '\n\n'.join(lines) if cmd == '/coming' else '\n'.join(lines), parse='HTML')
        elif cmd == '/desk':
            q = arg.split()
            link_desk(st, chat, (q[0] if q else '').lower(), q[1] if len(q) > 1 else '')
        elif cmd in ('/ofs', '/ofsdemat'):
            import ofscard   # exchange OFS (owner 9 Dec 2026)
            ofscard.on_command(chat, cmd, arg, now)
        elif cmd == '/pause':
            st['paused'] = True
            A.send(chat, '⏸ IPO planning cards paused. /resume to start again.')
        elif cmd == '/resume':
            st['paused'] = False
            A.send(chat, '▶️ IPO planning cards on.')
        elif cmd == '/ipo':
            k = A.key(arg)
            hits = [i for i in ipos.get('ipos', []) if k and k[:6] in A.key(i['name'])] or \
                   [i for i in ipos.get('ipos', []) if i.get('status') == 'open' and not arg]
            if not hits:
                A.send(chat, 'No IPO found for "%s".' % arg)
            for i in hits[:4]:
                send_card(st, i, 'On request', now, anchors)
        else:
            A.send(chat, 'WishCo IPO Desk bot\n/market — IPO market today\n/open — cards of all open IPOs\n/closing — IPOs closing today\n'
                         '/coming — coming IPOs list\n/refunds — refund calendar\n/forms 28 — number of applications\n/plan bhni | shni | retail — my plan (★)\n'
                         '/rate 9 — bank interest %% a year\n/ipo name — card now\n/ofs — exchange OFS cards · /ofs name · /ofsdemat 28\n/market — IPO market today\n/pause · /resume\nNow: %d forms · plan %s · %g%% · %s' % (
                             st['forms'], dict((k, l) for k, l, _ in CATS)[st['plan']], st['rate'], 'paused' if st.get('paused') else 'on'))


# ---------------------------------------------------------------- when to send
def due(st, i, now, anchors):
    """List of (key, event label) due for this IPO now."""
    O, C = pdate(i.get('open')), pdate(i.get('close'))
    if not O or not C or not i.get('high'):
        return []
    today, t, c = now.date(), tod(now), A.key(i['name'])
    if today > C:
        return []
    out = []
    out.append((c + '|new', 'New IPO · %s' % (i.get('board') or '')))
    a = match_anchor(i, anchors)
    if a and a.get('found') and t >= '19:00':
        out.append((c + '|anchor', 'Anchor book in'))
    if today == O - datetime.timedelta(days=1) or (O.weekday() == 0 and today == O - datetime.timedelta(days=3)):
        if t >= '20:00':
            out.append((c + '|eve', 'Opens tomorrow'))
    if O <= today < C:
        if today == O and t >= '10:30':
            out.append((c + '|open', 'Day 1 · opened today'))
        elif today > O and t >= '17:30':
            out.append((c + '|eod|' + today.isoformat(), 'Day-end subscription'))
    # closing day: per-IPO planning cards stopped (owner 5 Dec 2026 LIVE) -- the one
    # "Closing · Live subscription" card (closingcard.py) goes out at its own times instead
    return out


def main():
    if not A.TOKEN:
        print('plancard: TELEGRAM_BOT_TOKEN not set — nothing sent')
        return
    now = now_ist()
    al = load(os.path.join(D, 'alerts_state.json'), {})
    st = load(STATE, {})
    st.setdefault('forms', 28); st.setdefault('plan', 'b'); st.setdefault('rate', 9.0)
    st.setdefault('sent', {}); st.setdefault('gmp', {}); st.setdefault('offset', al.get('offset', 0))
    st['owner'] = st.get('owner') or al.get('owner')
    st['chats'] = st.get('chats') or al.get('chats') or ([st['owner']] if st.get('owner') else [])
    if not st['chats']:
        print('plancard: no owner chat yet')
        return
    ipos = load(os.path.join(D, 'ipos.json'), {})
    anchors = load(os.path.join(D, 'anchors.json'), {})
    if st.get('menu') != 4:   # 4 = /desk added (9 Dec 2026)
        A.tg('setMyCommands', commands=[{'command': c, 'description': d} for c, d in MENU])
        A.tg('setChatMenuButton', menu_button={'type': 'commands'})
        st['menu'] = 4
    commands(st, now, ipos, anchors)
    try:
        import history
        n = history.record(ipos, now)
        if n:
            print('history: %d closed IPO(s) added' % n)
    except Exception as e:
        print('history record failed', e)
    live = [i for i in ipos.get('ipos', []) if i.get('status') in ('open', 'upcoming')]
    live.sort(key=lambda i: (i.get('close') or '9999', i.get('name')))
    if not st.get('seeded'):
        # first run: everything already known counts as "seen"; one sample card so the owner sees the new format now
        for i in live:
            for k, _ in due(st, i, now, anchors):
                if k.endswith('|new') or k.endswith('|anchor'):
                    st['sent'][k] = now.isoformat()
        st['seeded'] = now.isoformat()
        smps = [i for i in live if any(n in A.key(i['name']) for n in ('integris', 'matangi'))][:2] or live[:1]
        if smps:
            for chat in st['chats']:
                A.send(chat, '🆕 WishCo IPO planning cards are LIVE (old alerts are off).\nSamples below: Integris Medtech (opens 4 Dec) and '
                             'Matangi Rubber (closes today, live subscription). Cards come by the agreed timetable; quiet 21:00–08:00.\n'
                             '/help for settings (forms, plan, bank rate, pause).')
            for smp in smps:
                w = send_card(st, smp, 'Sample', now, anchors)
                if w:
                    st['gmp'][A.key(smp['name'])] = {'g': w['gmp'], 't': now.isoformat()}
        save(STATE, st)
        return
    if st.get('resend'):   # one-time corrected samples (financials were not read in the first samples)
        lab = st.pop('resend_label', None) or 'Sample'
        for n in st.pop('resend'):
            for i in [x for x in live if n in A.key(x['name'])][:1]:
                send_card(st, i, lab, now, anchors)
    if st.get('test_calc'):   # one-time TEST card: buttons open the TEST app (v3.11.19) Calculator
        for n in st.pop('test_calc'):
            for i in [x for x in live if n in A.key(x['name'])][:1]:
                for chat in st['chats']:
                    A.send(chat, '🧪 TEST · the Calculator and Change plan buttons on the next card open the TEST app straight on the Calculator with this IPO selected.')
                send_card(st, i, 'TEST · Calculator button', now, anchors, ch='test')
    if st.get('market_sample'):   # one-time sample of the market overview card
        st.pop('market_sample')
        import marketcard
        marketcard.send(st, now, 'Sample · IPO market today')
    if st.get('paused') or quiet(now):
        save(STATE, st)
        return
    mk = 'market|' + now.date().isoformat()
    if st.get('market_daily') and tod(now) >= '09:00' and mk not in st['sent']:
        import marketcard
        marketcard.send(st, now)
        st['sent'][mk] = now.isoformat()
    for i in live:
        c = A.key(i['name'])
        todo = [(k, e) for k, e in due(st, i, now, anchors) if k not in st['sent']]
        # GMP move 10%+ or net after interest turning negative, max once an hour
        last = st['gmp'].get(c)
        P = i.get('high')
        g = i.get('gmp')
        if not todo and last and g is not None and last.get('g') is not None and pdate(i.get('close')) and now.date() <= pdate(i.get('close')):
            moved = abs(g - last['g']) >= max(1.0, abs(last['g']) * 0.10)
            age = (now - datetime.datetime.fromisoformat(last['t'])).total_seconds()
            if moved and age >= 3600:
                todo = [(c + '|gmp|' + now.strftime('%m%d%H'), 'GMP %s → %s' % (rs(last['g']), rs(g)))]
        if not todo:
            continue
        ev = ' · '.join(e for _, e in todo)
        w = send_card(st, i, ev, now, anchors)
        for k, _ in todo:
            st['sent'][k] = now.isoformat()
        if w:
            me = next((x for x in w['cats'] if x['me']), None)
            neg = bool(me and me['loan'] is not None and me['loan'] < 0)
            st['gmp'][c] = {'g': w['gmp'], 'neg': neg, 't': now.isoformat()}
    cut = (now - datetime.timedelta(days=60)).isoformat()
    st['sent'] = {k: v for k, v in st['sent'].items() if v >= cut}
    save(STATE, st)


if __name__ == '__main__':
    main()
