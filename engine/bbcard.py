"""WishCo Buyback Desk -- separate Telegram bot (owner 3 Dec 2026).  Standard library + Pillow (crop).

Bot token: GitHub secret TELEGRAM_BUYBACK_TOKEN.  No token -> nothing is sent.  First /start = owner.
One card per tender buyback: 1 today's price vs buyback price · 2 dates strip (last buy, record, tender, accepted,
money + shares back) with "do now" · 3 size · 4 has the price already run (1, 1.5, 2, 3 months; pre-news price) ·
5 chance, gain and risk for N demat x amount (acceptance probability from the WishCo model) · 6 verdict.
Prices: data/buybacks.json (Chittorgarh) for today's price; 3-month history from Yahoo Finance (NSE symbol .NS).
Sends: new tender buyback · 2 days before the last buy day · tender open day · day before tender close (10:00 IST);
quiet 21:00-08:00.  Commands: /buyback /open /upcoming /plan 28 200000 /pause /resume /help
"""
import json, os, re, sys, math, html, datetime, tempfile, urllib.request, urllib.parse, uuid
sys.path.insert(0, os.path.dirname(__file__))
from common import get, now_ist, load, save
import cards

D = os.path.join(os.path.dirname(__file__), '..', 'data')
STATE = os.path.join(D, 'bb_plan_state.json')
PRICES = os.path.join(D, 'bb_prices.json')
TOKEN = os.environ.get('TELEGRAM_BUYBACK_TOKEN', '').strip()
API = 'https://api.telegram.org/bot%s/' % TOKEN
MENU = [('buyback', 'Cards of all tender buybacks'), ('upcoming', 'Buybacks where you can still buy'), ('open', 'Open-market buybacks list'),
        ('plan', 'Demat and amount: /plan 28 200000'), ('pause', 'Stop cards for now'), ('resume', 'Start cards again'), ('help', 'All commands')]


# ---------------------------------------------------------------- Telegram
def tg(method, **p):
    data = urllib.parse.urlencode({k: (json.dumps(v) if isinstance(v, (dict, list)) else v) for k, v in p.items()}).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(API + method, data=data), timeout=20) as r:
            return json.loads(r.read().decode())
    except Exception as e:
        return {'ok': False, 'description': str(e)}


def send(chat, text, parse='HTML'):
    r = tg('sendMessage', chat_id=chat, text=text[:4000], parse_mode=parse, disable_web_page_preview='true')
    if not r.get('ok'):
        print('bb send failed', r.get('description'))


def photo(chat, png, cap):
    b = uuid.uuid4().hex
    parts = [('--%s\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n' % (b, k, v)).encode()
             for k, v in {'chat_id': str(chat), 'caption': cap[:1024], 'parse_mode': 'HTML'}.items()]
    parts.append(('--%s\r\nContent-Disposition: form-data; name="photo"; filename="bb.png"\r\nContent-Type: image/png\r\n\r\n' % b).encode()
                 + open(png, 'rb').read() + b'\r\n')
    parts.append(('--%s--\r\n' % b).encode())
    try:
        req = urllib.request.Request(API + 'sendPhoto', data=b''.join(parts), headers={'Content-Type': 'multipart/form-data; boundary=' + b})
        with urllib.request.urlopen(req, timeout=40) as r:
            return json.loads(r.read().decode()).get('ok')
    except Exception as e:
        print('bb photo failed', e)
        return False


# ---------------------------------------------------------------- helpers
def esc(s):
    return html.escape(str(s if s is not None else ''))


def pd(s):
    try:
        return datetime.date.fromisoformat(str(s)[:10])
    except Exception:
        return None


def dm(d):
    return '%d %s' % (d.day, d.strftime('%b')) if d else '—'


def inr(v, dec=0):
    if v is None:
        return '—'
    s = ('%.' + str(dec) + 'f') % abs(v)
    ip, _, fp = s.partition('.')
    if len(ip) > 3:
        ip = re.sub(r'(\d)(?=(\d\d)+$)', r'\1,', ip[:-3]) + ',' + ip[-3:]
    return ('−' if v < 0 else '') + '₹' + ip + ('.' + fp if fp else '')


def lakh(v):
    if v is None:
        return '—'
    a = abs(v)
    s = ('₹%.2f Cr' % (a / 1e7)) if a >= 1e7 else ('₹%.2f L' % (a / 1e5)) if a >= 1e5 else inr(a)
    return ('−' if v < 0 else '') + s


def norm_cdf(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


# ---------------------------------------------------------------- prices (Yahoo Finance, NSE)
def symbol(name, cache):
    k = name.lower()
    if k in cache:
        return cache[k]
    q = re.sub(r'\b(ltd|limited|co)\b\.?', '', name, flags=re.I).strip()
    try:
        j = json.loads(get('https://query2.finance.yahoo.com/v1/finance/search?q=%s&quotesCount=6&newsCount=0' % urllib.parse.quote(q)))
        s = next((x['symbol'] for x in j.get('quotes', []) if str(x.get('symbol', '')).endswith('.NS')), None) or \
            next((x['symbol'] for x in j.get('quotes', []) if str(x.get('symbol', '')).endswith('.BO')), None)
    except Exception as e:
        print('bb symbol', name, e)
        s = None
    cache[k] = s
    return s


def history(sym):
    """[(date, close, volume)] for about 4 months."""
    try:
        j = json.loads(get('https://query1.finance.yahoo.com/v8/finance/chart/%s?range=4mo&interval=1d' % urllib.parse.quote(sym)))
        r = j['chart']['result'][0]
        ts, q = r['timestamp'], r['indicators']['quote'][0]
        out = []
        for t, c, v in zip(ts, q['close'], q['volume']):
            if c:
                out.append((datetime.datetime.fromtimestamp(t, datetime.timezone(datetime.timedelta(hours=5, minutes=30))).date(), c, v or 0))
        return out
    except Exception as e:
        print('bb history', sym, e)
        return []


def price_check(h, today, record, now_price=None):
    if not h:
        return None
    last = now_price or h[-1][1]
    def back(days):
        d = today - datetime.timedelta(days=days)
        old = [x for x in h if x[0] <= d]
        return (last / old[-1][1] - 1) * 100 if old else None
    # pre-news: close before the biggest-volume day within 75 days before the record date (or today)
    end = record or today
    win = [i for i, x in enumerate(h) if end - datetime.timedelta(days=75) <= x[0] <= end]
    pre = None
    if win:
        j = max(win, key=lambda i: h[i][2])
        if j > 0:
            pre = (h[j - 1][0], h[j - 1][1])
    return {'m1': back(30), 'm15': back(45), 'm2': back(60), 'm3': back(90), 'pre': pre, 'last': last,
            'since': ((last / pre[1] - 1) * 100) if pre else None}


# ---------------------------------------------------------------- acceptance model (7 Dec 2026)
# Fitted on real small-shareholder results of past tender buybacks (data/bb_history.json, ipoguru.in):
#   ln(acceptance) = B0 + B1 * premium over the pre-news price (%) + B2 * ln(buyback size, % of equity)
# Bigger premium -> more people tender -> lower acceptance; bigger buyback (% of company) -> more traders -> lower.
# Leave-one-out check on 21 results: median miss x1.26 (old sure-ratio x multiple model: x1.86).
# Never below the sure (entitlement) ratio, never above 100%.  Refitted by itself from bb_history.json on every run.
HIST = os.path.join(D, 'bb_history.json')
MODEL = {'b': [-0.0657, -0.0358, -0.1656], 'sd': 0.38, 'n': 21}
PMAX = 45.0          # premium above the highest seen is treated as 45% (no guessing outside the data)
SIZE_DEF = 3.0       # buyback size % when not known
RECORD_FALL = 4.5    # average fall on the record (ex) date, % (study of 3 Dec 2026)


def _solve(A, y):
    n = len(A[0])
    M = [[sum(r[i] * r[j] for r in A) for j in range(n)] + [sum(r[i] * v for r, v in zip(A, y))] for i in range(n)]
    for c in range(n):
        piv = max(range(c, n), key=lambda r: abs(M[r][c]))
        M[c], M[piv] = M[piv], M[c]
        if abs(M[c][c]) < 1e-12:
            return None
        for r in range(n):
            if r != c:
                f = M[r][c] / M[c][c]
                M[r] = [x - f * z for x, z in zip(M[r], M[c])]
    return [M[i][n] / M[i][i] for i in range(n)]


def refit():
    """Refit the model from bb_history.json (only rows with acceptance < 100% and known pre-news price and size)."""
    rows = [r for r in load(HIST, {}).get('rows', []) if r.get('pre') and r.get('pct') and r.get('acc') and r['acc'] < 100]
    if len(rows) < 15:
        return
    A = [[1.0, min(PMAX, (r['price'] / r['pre'] - 1) * 100), math.log(r['pct'])] for r in rows]
    y = [math.log(r['acc'] / 100) for r in rows]
    b = _solve(A, y)
    if not b or b[1] > 0:
        return
    res = [v - sum(x * c for x, c in zip(row, b)) for row, v in zip(A, y)]
    sd = max(0.38, math.sqrt(sum(e * e for e in res) / max(1, len(res) - 3)))
    MODEL.update(b=b, sd=sd, n=len(rows))


def prem_pre(P, pre, M):
    base = pre or M
    return (P / base - 1) * 100 if base else 0.0


def med_acc(pp, pct, ent):
    """Most likely small-shareholder acceptance, % (median of the model)."""
    b = MODEL['b']
    a = math.exp(b[0] + b[1] * max(0.0, min(PMAX, pp)) + b[2] * math.log(pct or SIZE_DEF)) * 100
    return max(ent or 0.0, min(100.0, a))


def p_at_least(x, med, ent):
    """Chance that acceptance comes in at x % or more."""
    if ent and x <= ent + 1e-9:
        return 0.99
    if x >= 100:
        x = 99.5
    raw = med * math.exp(0)  # med already floored at ent
    return max(0.0, min(0.99, 1 - norm_cdf((math.log(x) - math.log(raw)) / MODEL['sd'])))


def buy_upto(P, pre, med):
    a = med / 100
    return a * P + (1 - a) * pre


def breakeven(P, M, drop):
    """Acceptance % at which gain on accepted shares = loss on returned shares falling `drop` %."""
    d = M * drop / 100
    return 100 * d / ((P - M) + d) if (P - M) + d > 0 else 100.0


# ---------------------------------------------------------------- company health (screener.in)
def health(sym, cache):
    """{'pe':x,'roe':y,'weak':bool,'why':str} from screener.in; {} if not readable."""
    if not sym:
        return {}
    code = sym.split('.')[0]
    if code in cache:
        return cache[code]
    out = {}
    try:
        t = re.sub(r'<[^>]+>', ' ', get('https://www.screener.in/company/%s/' % code))
        t = re.sub(r'\s+', ' ', t.replace('&nbsp;', ' '))
        m = re.search(r'Stock P/E\s*([\-\d,.]+)', t)
        if m:
            out['pe'] = float(m.group(1).replace(',', ''))
        m = re.search(r'\bROE\s*([\-\d,.]+)\s*%', t)
        if m:
            out['roe'] = float(m.group(1).replace(',', ''))
    except Exception as e:
        print('bb health', code, e)
    why = []
    if out.get('pe') is not None and (out['pe'] <= 0 or out['pe'] > 60):
        why.append('loss-making' if out['pe'] <= 0 else 'P/E %.0f (costly)' % out['pe'])
    if out.get('roe') is not None and out['roe'] < 5:
        why.append('ROE %.1f%% (weak)' % out['roe'])
    out['weak'], out['why'] = bool(why), ', '.join(why)
    cache[code] = out
    return out


# ---------------------------------------------------------------- card
CSS = """*{box-sizing:border-box}body{margin:0;background:#0e1621;font-family:'Segoe UI',Roboto,'Noto Sans',Arial,sans-serif;padding:10px}
.card{width:400px;background:#fff;border-radius:14px;overflow:hidden;color:#2C2C2A;position:relative}
.wm{position:absolute;left:0;right:0;top:45%;text-align:center;font-size:90px;font-weight:700;color:rgba(24,95,165,.05);transform:rotate(-24deg)}
.hd{background:#185FA5;color:#fff;padding:10px 12px;display:flex;justify-content:space-between;align-items:center}
.est{border:1px solid rgba(255,255,255,.6);font-size:11px;padding:1px 6px;border-radius:5px}
.sec{padding:9px 10px;border-top:1px solid #E6F1FB}
.t{font-size:14px;font-weight:700;color:#0C447C;margin-bottom:7px;display:flex;align-items:center;gap:6px}
.n{display:inline-flex;align-items:center;justify-content:center;width:21px;height:21px;border-radius:50%;background:#185FA5;color:#fff;font-size:12px}
.now{display:grid;grid-template-columns:1.2fr 1fr;gap:8px}
.big{background:#E6F1FB;border-radius:12px;padding:8px 10px;color:#0C447C}.big small{font-size:12px}.big b{display:block;font-size:30px;line-height:1.15}
.side{display:grid;gap:5px}.s{border-radius:9px;padding:6px 9px;color:#fff}.s small{display:block;font-size:11px}.s b{font-size:16px}
.steps{display:grid;grid-template-columns:repeat(5,1fr);gap:3px}
.stp{text-align:center;border-radius:9px;padding:6px 2px;font-size:11px;line-height:1.3}.stp b{display:block;font-size:13px}
.done{background:#F1EFE8;color:#888780}.nowc{background:#E24B4A;color:#fff}.n1{background:#EEEDFE;color:#3C3489}.n2{background:#E1F5EE;color:#085041}.n0{background:#E6F1FB;color:#0C447C}
.do{margin-top:7px;background:#FCEBEB;color:#791F1F;border-radius:9px;padding:6px 9px;font-size:13px}
.g3{display:grid;grid-template-columns:repeat(3,1fr);gap:4px}.k{background:#F1F5FB;border-radius:8px;padding:5px 6px;font-size:11.5px;color:#5F5E5A}.k b{display:block;font-size:14px;color:#0C447C}
.g4{display:grid;grid-template-columns:repeat(4,1fr);gap:4px}.c{border-radius:8px;padding:5px 2px;text-align:center}.c small{display:block;font-size:11px}.c b{font-size:14px}
.up{background:#FCEBEB;color:#A32D2D}.dn{background:#EAF3DE;color:#27500A}.na{background:#F1EFE8;color:#888780}
.sig{margin-top:6px;border-radius:9px;padding:6px 9px;font-size:12.5px;line-height:1.45}
table{width:100%;border-collapse:collapse;font-size:13px;table-layout:fixed}th{font-weight:600;color:#5F5E5A;font-size:11px;padding:3px 2px;text-align:right}
td{padding:5px 2px;text-align:right;border-bottom:1px solid #F1EFE8;white-space:nowrap;font-weight:600}td:first-child,th:first-child{text-align:left}
tr.ml td{background:#FFF6E5}.pb{display:inline-block;font-size:11.5px;padding:1px 7px;border-radius:10px;color:#fff}
.pos{background:#EAF3DE;color:#27500A}.neg{background:#FCEBEB;color:#A32D2D}.gn{color:#633806}
.vd{border-radius:11px;padding:9px 11px;font-size:13.5px;line-height:1.45}.vd b{font-size:15px;display:block}
.ft{font-size:11px;color:#5F5E5A;padding:7px 10px;background:#F7F9FC;line-height:1.45}"""


def action(b, today, lb, rec, op, cl, ac, M, bu, pbe, hl, pp, be=None):
    """BUY / WAIT / AVOID / TENDER / NONE and a one-line reason."""
    if rec and not (lb and today <= lb):
        if cl and today <= cl:
            return 'TENDER', 'Record date over · no new buying. Holding? Tender all shares by %s.' % dm(cl)
        if ac and today <= ac:
            return 'NONE', 'Tender closed · acceptance result on %s.' % dm(ac)
        if op and today < op:
            return 'TENDER', 'Record date over · tender window opens %s.' % dm(op)
        return 'NONE', 'Buyback finished.'
    bes = ('break-even needs %.0f%% accepted, chance %d%%' % (be, round(pbe * 100))) if be and be < 100 else 'no break-even risk'
    if hl.get('weak'):
        return 'AVOID', 'Weak company: %s · %s.' % (hl['why'], bes)
    if be and be < 100 and pbe < 0.4:
        return 'AVOID', 'Price already ran up: %s.' % bes
    if bu and M > bu:
        return 'WAIT', 'Today %s is above the buy-up-to %s · %s.' % (inr(M, 2), inr(bu, 2), bes)
    if pbe >= 0.6:
        return 'BUY', ('Below buy-up-to %s · ' % inr(bu, 2) if bu else '') + bes + ('' if not lb else ' · last buy day %s.' % dm(lb))
    return 'WAIT', 'Not safe enough yet: %s.' % bes


def build(b, st, today, prices, syms):
    P, M = b.get('price'), b.get('mp')
    if not P or not M:
        return None
    prem = (P / M - 1) * 100
    rs, rg = b.get('ratioS'), b.get('ratioG')
    ent = (rs[0] / rs[1] * 100) if rs else None
    lb, rec, op, cl, ac, se = (pd(b.get(k)) for k in ('lastBuy', 'record', 'open', 'close', 'accept', 'settle'))
    se = se or (ac + datetime.timedelta(days=3) if ac else None)
    sym = symbol(b['name'], syms)
    pc = price_check([x for x in history(sym) if x[0] <= today], today, rec, M) if sym else None
    if pc and pc.get('last'):
        M = pc['last'] if not b.get('mp') else M
    N, A = st['demat'], st['amount']
    sh = int(A // M)
    # steps
    stps = [(lb, 'Last buy', 'ti-shopping-cart'), (rec, 'Record', 'flag'), (op, 'Tender', 'send'), (ac, 'Accepted', 'checklist'), (se, 'Money + shares back', 'cash')]
    def cls(i):
        d = stps[i][0]
        if i == 2 and op and cl and op <= today <= cl:
            return 'nowc'
        if d and d < today and not (i == 2 and cl and today <= cl):
            return 'done'
        return ['n0', 'n0', 'n0', 'n1', 'n2'][i]
    tender_txt = ('%s–%s' % (dm(op), dm(cl))) if (op and cl) else '—'
    steps = ''.join('<div class="stp %s"><b>%s</b>%s%s</div>' % (cls(i), tender_txt if i == 2 else dm(d), lab,
                    ' ✓' if cls(i) == 'done' else (' · NOW' if cls(i) == 'nowc' else '')) for i, (d, lab, _) in enumerate(stps))
    if lb and today <= lb:
        do = 'Buy before close on %s to be eligible (shares must be in demat on the record date %s)' % (dm(lb), dm(rec))
    elif op and cl and op <= today <= cl:
        do = 'Holding since the record date? Tender all shares through your broker by %s' % dm(cl)
    elif op and today < op:
        do = 'Record date over · tender window opens %s' % dm(op)
    elif ac and today <= ac:
        do = 'Tender closed · acceptance result on %s' % dm(ac)
    else:
        do = 'Dates not announced yet · watch for the record date' if not rec else 'Buyback finished'
    # size
    size = ('<div class="g3"><div class="k">Bought back<b>%s</b>%s</div><div class="k">Small holders<b>%s</b>%s</div><div class="k">Sure ratio<b>%s</b>%s</div></div>' % (
        ('%.2f Cr sh' % (b['shares'] / 1e7)) if b.get('shares') else '—', ('%.2f%% of company' % b['pct']) if b.get('pct') else inr(b.get('amt') or 0) + ' Cr',
        ('%.2f Cr sh' % (b['sharesS'] / 1e7)) if b.get('sharesS') else '—', ('%d%% of buyback' % round(b['sharesS'] / b['shares'] * 100)) if (b.get('sharesS') and b.get('shares')) else 'after letter',
        (('≈ ' if b.get('ratioEst') else '') + '%d : %d' % tuple(rs) + (' est.' if b.get('ratioEst') else '')) if rs else '—', ('%.1f%% minimum' % ent) if ent else 'after letter of offer'))
    # price check
    def cc(v, lab):
        return '<div class="c %s"><small>%s</small><b>%s</b></div>' % ('na' if v is None else 'up' if v > 3 else 'dn', lab, '—' if v is None else '%+.1f%%' % v)
    if pc:
        g4 = cc(pc['m1'], '1 month') + cc(pc['m15'], '1.5 months') + cc(pc['m2'], '2 months') + cc(pc['m3'], '3 months')
        fall = ((M - pc['pre'][1]) / M * 100) if pc.get('pre') and pc['pre'][1] < M else None
        sig = ('<div class="sig" style="background:#FAEEDA;color:#633806">Up %.1f%% since the news (%s on %s). Back there = about −%.0f%% on shares that come back.</div>' % (
            pc['since'], inr(pc['pre'][1], 2), dm(pc['pre'][0]), fall) if (fall and pc['since'] and pc['since'] > 3) else
            '<div class="sig" style="background:#EAF3DE;color:#27500A">No run-up after the news: price is not above the pre-news level.</div>')
    else:
        g4, sig, fall = cc(None, '1 month') + cc(None, '1.5 months') + cc(None, '2 months') + cc(None, '3 months'), '', None
    pre = pc['pre'][1] if (pc and pc.get('pre')) else None
    pp = prem_pre(P, pre, M)
    med = med_acc(pp, b.get('pct'), ent)
    est = not ent
    risk_drop = max(fall or 0, RECORD_FALL)
    be = breakeven(P, M, risk_drop)
    pbe = p_at_least(be, med, ent) if be < 100 else 0.0
    hl = health(sym, st.setdefault('health', {})) if sym else {}
    bu = buy_upto(P, pre, med) if pre else None
    can_buy = not rec or (lb and today <= lb)
    if bu:
        ok = M <= bu
        bubox = ('<div style="margin-top:7px;border-radius:11px;padding:7px 10px;background:%s;color:#fff;display:flex;justify-content:space-between;align-items:center">'
                 '<div><div style="font-size:12px">Buy up to</div><div style="font-size:24px;font-weight:700">%s</div></div>'
                 '<div style="text-align:right;font-size:12.5px;line-height:1.4">%s<br>%s</div></div>') % (
            ('#3B6D11' if ok else '#E24B4A') if can_buy else '#888780', inr(bu, 2),
            ('Today %s · %s below ✓' % (inr(M, 2), inr(bu - M, 2))) if ok else ('Today %s · %s above ✗' % (inr(M, 2), inr(M - bu, 2))),
            ('worth buying' if ok else 'wait for a dip') if can_buy else 'record date over · no new buying')
    else:
        bubox = ''
    # health line (section 4)
    if hl.get('pe') is not None or hl.get('roe') is not None:
        hline = '<div class="sig" style="background:%s;color:%s">Company: P/E %s · ROE %s%s</div>' % (
            '#FCEBEB' if hl.get('weak') else '#EAF3DE', '#791F1F' if hl.get('weak') else '#27500A',
            ('%.1f' % hl['pe']) if hl.get('pe') is not None else '—', ('%.1f%%' % hl['roe']) if hl.get('roe') is not None else '—',
            (' · ' + esc(hl['why'])) if hl.get('weak') else ' · looks fine')
    else:
        hline = '<div class="sig" style="background:#F1EFE8;color:#5F5E5A">Company valuation not read today (screener.in) · check P/E before buying</div>'
    # matrix
    rows, best = '', None
    entr = round(ent, 1) if ent else None
    levels = sorted(({entr} if entr else set()) | {x for x in (10, 15, 25, 35, 50, 75, 100) if not ent or ent < x})
    levels = [x for x in levels if x == entr or p_at_least(x, med, ent) >= 0.02][:6]
    ml = min(levels, key=lambda x: abs(math.log(x) - math.log(med)))
    for x in levels:
        acc = int(sh * x / 100)
        g = N * acc * (P - M)
        rem = N * (sh - acc) * M
        n1, n2 = g, g - rem * risk_drop / 100
        p = p_at_least(x, med, ent)
        col = '#3B6D11' if p >= 0.75 else '#639922' if p >= 0.5 else '#EF9F27' if p >= 0.25 else '#E24B4A'
        rows += '<tr class="%s"><td>%s%s</td><td><span class="pb" style="background:%s">%s</span></td><td class="%s">%s</td><td class="%s">%s</td></tr>' % (
            'ml' if x == ml else '', ('%.1f%%' % x) if x == entr else '%d%%' % x, ' sure' if x == entr else (' likely' if x == ml else ''), col,
            '%d%%' % round(p * 100) if p >= 0.01 else '<1%', 'pos' if n1 >= 0 else 'neg', lakh(n1), 'pos' if n2 >= 0 else 'neg', lakh(n2))
        if x == ml:
            best = (x, n1, n2)
    bel = ('<div style="margin-top:6px;border-radius:9px;padding:6px 9px;font-size:13px;background:%s;color:%s"><b>Break-even: %.0f%% accepted</b> (if price falls %d%%) · chance %d%%</div>' % (
        '#EAF3DE' if pbe >= 0.6 else '#FAEEDA' if pbe >= 0.4 else '#FCEBEB', '#27500A' if pbe >= 0.6 else '#633806' if pbe >= 0.4 else '#791F1F',
        be, round(risk_drop), round(pbe * 100))) if be < 100 else ''
    mat = ('<table><colgroup><col style="width:24%%"><col style="width:17%%"><col><col></colgroup>'
           '<tr><th>Accepted</th><th>Chance</th><th>Price same</th><th>Price −%d%%</th></tr>%s</table>%s'
           '<div style="font-size:11px;color:#5F5E5A;margin-top:4px">Chance = acceptance at least that level · most likely %.0f%%%s · WishCo model on %d past buybacks (premium %.0f%%, size %s)</div>' % (
               round(risk_drop), rows, bel, med, ' (est., ratio not out yet)' if est else '', MODEL['n'], pp,
               ('%.2f%% of company' % b['pct']) if b.get('pct') else 'not known'))
    # action
    act, why = action(b, today, lb, rec, op, cl, ac, M, bu, pbe, hl, pp, be)
    AC = {'BUY': ('#EAF3DE', '#27500A'), 'WAIT': ('#FAEEDA', '#633806'), 'AVOID': ('#FCEBEB', '#791F1F'),
          'TENDER': ('#E6F1FB', '#0C447C'), 'NONE': ('#F1EFE8', '#5F5E5A')}
    LB = {'BUY': 'Buy', 'WAIT': 'Wait', 'AVOID': 'Avoid', 'TENDER': 'Tender only', 'NONE': 'No action'}
    bg, fg = AC[act]
    tail = (' Most likely about %.0f%% accepted: %s if price holds, %s if it falls %d%%.' % (med, lakh(best[1]), lakh(best[2]), round(risk_drop))) if best and act != 'NONE' else ''
    vd = '<div class="vd" style="background:%s;color:%s"><b>%s</b>%s%s</div>' % (bg, fg, LB[act], esc(why), tail)
    abadge = '<span style="background:%s;color:%s;font-weight:700;font-size:13px;padding:3px 9px;border-radius:8px;white-space:nowrap">%s</span>' % (bg, fg, LB[act])
    page = ('<!doctype html><html><head><meta charset="utf-8"><style>%s</style></head><body><div class="card"><div class="wm">WishCo</div>' % CSS +
            '<div class="hd"><div><div style="font-size:18px;font-weight:700">%s · Buyback</div><div style="font-size:12px;color:#E6F1FB">Tender offer · %d demat × %s · %s</div></div><div style="text-align:right">%s<div class="est" style="margin-top:4px">ESTIMATE</div></div></div>' % (
                esc(re.sub(r'\s+(Ltd\.?|Limited)$', '', b['name'])), N, lakh(A), dm(today), abadge) +
            '<div class="sec" style="border-top:0"><div class="t"><span class="n">1</span>What is on offer?</div><div class="now"><div class="big"><small>Today\'s price</small><b>%s</b><small>%s</small></div>'
            '<div class="side"><div class="s" style="background:#378ADD"><small>Buyback price</small><b>%s</b></div><div class="s" style="background:#EF9F27"><small>Gap</small><b>%+.1f%%</b></div></div></div>%s</div>' % (
                inr(M, 2), 'price on ' + dm(pd(b.get('mpDate')) or today), inr(P), prem, bubox) +
            '<div class="sec"><div class="t"><span class="n">2</span>Dates</div><div class="steps">%s</div><div class="do"><b>Do now:</b> %s</div></div>' % (steps, esc(do)) +
            '<div class="sec"><div class="t"><span class="n">3</span>How big is it?</div>%s</div>' % size +
            '<div class="sec"><div class="t"><span class="n">4</span>Has the price already run?</div><div class="g4">%s</div>%s%s</div>' % (g4, sig, hline) +
            '<div class="sec"><div class="t"><span class="n">5</span>Chance, gain and risk · %s in %d demat</div>%s</div>' % (lakh(N * sh * M), N, mat) +
            '<div class="sec"><div class="t"><span class="n">6</span>Action</div>%s</div>' % vd +
            '<div class="ft">Small shareholder = up to ₹2 lakh on the record date · charges and tax not taken off · not investment advice</div></div></body></html>')
    if bu and can_buy:
        do = ('Buy up to %s · ' % inr(bu, 2)) + do
    cap = '<b>%s · %s</b> · buyback %s vs %s (%+.1f%%) · %s' % (LB[act], esc(b['name']), inr(P), inr(M, 2), prem, esc(why))
    return page, cap, (bu if can_buy else None), M, act, med


def card(st, b, today, prices, syms, label=''):
    r = build(b, st, today, prices, syms)
    if not r:
        return
    page, cap = r[0], r[1]
    png = os.path.join(tempfile.mkdtemp(), 'bb.png')
    if label:
        cap = '<b>%s</b>\n' % esc(label) + cap
    for chat in st['chats']:
        if not (cards.render(page, png) and photo(chat, png, cap)):
            send(chat, cap)


# ---------------------------------------------------------------- main
def fetch_result(name):
    """Small-shareholder acceptance % from ipoguru.in's buyback list, or None."""
    try:
        t = re.sub(r'<[^>]+>', ' ', get('https://www.ipoguru.in/buyback'))
        t = re.sub(r'\s+', ' ', t.replace('&nbsp;', ' ').replace('&amp;', '&'))
    except Exception as e:
        print('bb result', e)
        return None
    key = re.sub(r'\b(ltd|limited|the|co|corp|corporation|of|india|and|&)\b\.?', ' ', name.lower())
    words = [w for w in re.findall(r'[a-z]+', key) if len(w) > 2][:2]
    if not words:
        return None
    for m in re.finditer(re.escape(words[0]), t.lower()):
        seg = t[m.start(): m.start() + 260]
        if all(w in seg.lower() for w in words):
            r = re.search(r'Small accepted\s*([\d.]+)\s*%', seg)
            if r:
                return float(r.group(1))
            if re.search(r'Waiting for acceptance', seg):
                return None
    return None


def tenders(L, today):
    out = []
    for b in L:
        if b.get('type') != 'tender' or not b.get('price'):
            continue
        cl = pd(b.get('close'))
        if cl and cl < today:
            continue
        out.append(b)
    return sorted(out, key=lambda b: (pd(b.get('lastBuy')) or pd(b.get('close')) or datetime.date(2099, 1, 1)))


def main():
    if not TOKEN:
        print('bbcard: TELEGRAM_BUYBACK_TOKEN not set — nothing sent')
        return
    refit()
    print('bbcard: model n=%d b=%s sd=%.2f' % (MODEL['n'], [round(x, 4) for x in MODEL['b']], MODEL['sd']))
    now = now_ist()
    today = now.date()
    st = load(STATE, {})
    st.setdefault('demat', 28); st.setdefault('amount', 200000); st.setdefault('sent', {}); st.setdefault('offset', 0); st.setdefault('chats', [])
    syms = st.setdefault('syms', {})
    bb = load(os.path.join(D, 'buybacks.json'), {})
    L = bb.get('items', [])
    if st.get('menu') != 1:
        tg('setMyCommands', commands=[{'command': c, 'description': d} for c, d in MENU])
        tg('setChatMenuButton', menu_button={'type': 'commands'})
        st['menu'] = 1
    r = tg('getUpdates', offset=st['offset'], timeout=0, allowed_updates=['message'])
    me = tg('getMe')
    print('bbcard: bot check', 'OK @' + me['result'].get('username', '') if me.get('ok') else 'FAILED ' + str(me.get('description')),
          '· updates', len(r.get('result', [])) if r.get('ok') else 'FAILED ' + str(r.get('description')), '· owner', 'set' if st.get('owner') else 'not yet')
    for u in r.get('result', []) if r.get('ok') else []:
        st['offset'] = u['update_id'] + 1
        m = u.get('message') or {}
        txt, uid, chat = (m.get('text') or '').strip(), (m.get('from') or {}).get('id'), (m.get('chat') or {}).get('id')
        if not txt.startswith('/'):
            continue
        cmd, arg = txt.split()[0].split('@')[0].lower(), txt.split()[1:]
        if cmd == '/start' and not st.get('owner'):
            st['owner'], st['chats'] = uid, [chat]
            send(chat, '✅ WishCo Buyback Desk is set up. You are the owner.\nCards: new tender buyback · 2 days before the last buy day · tender open · day before tender close.\n/help for commands.')
            continue
        if uid != st.get('owner'):
            send(chat, 'This is a private bot.')
            continue
        if cmd == '/buyback' or cmd == '/upcoming':
            T = tenders(L, today)
            if cmd == '/upcoming':
                T = [b for b in T if not pd(b.get('record')) or (pd(b.get('lastBuy')) and pd(b.get('lastBuy')) >= today)]
            if not T:
                send(chat, 'No tender buyback %s right now.' % ('to buy into' if cmd == '/upcoming' else 'open or coming'))
            for b in T[:6]:
                card(st, b, today, None, syms)
        elif cmd == '/open':
            O = [b for b in L if b.get('type') == 'open' and b.get('price')]
            lines = ['<b>Open-market buybacks</b> (company buys from the market up to the max price)']
            for b in O:
                lines.append('• <b>%s</b> — max %s vs %s (%+.1f%%) · till %s' % (esc(b['name']), inr(b['price']), inr(b.get('mp'), 2),
                             ((b['price'] / b['mp'] - 1) * 100) if b.get('mp') else 0, dm(pd(b.get('close')))))
            send(chat, '\n'.join(lines))
        elif cmd == '/plan' and arg and arg[0].isdigit():
            st['demat'] = max(1, min(500, int(arg[0])))
            if len(arg) > 1 and arg[1].replace(',', '').isdigit():
                st['amount'] = max(10000, min(200000, int(arg[1].replace(',', ''))))
            send(chat, 'Plan: %d demat × %s each.' % (st['demat'], lakh(st['amount'])))
        elif cmd == '/pause':
            st['paused'] = True
            send(chat, '⏸ Buyback cards paused. /resume to start again.')
        elif cmd == '/resume':
            st['paused'] = False
            send(chat, '▶️ Buyback cards on.')
        else:
            send(chat, 'WishCo Buyback Desk\n/buyback — cards of tender buybacks\n/upcoming — where you can still buy\n/open — open-market list\n'
                       '/plan 28 200000 — demat and amount (max ₹2 lakh)\n/pause · /resume\nNow: %d demat × %s%s' % (
                           st['demat'], lakh(st['amount']), ' · paused' if st.get('paused') else ''))
    if not st.get('chats'):
        save(STATE, st)
        return
    if not st.get('seeded'):
        for b in L:
            st['sent']['%s|new' % b.get('id')] = now.isoformat()
        st['seeded'] = now.isoformat()
        T = tenders(L, today)
        for b in T[:3]:
            card(st, b, today, None, syms, 'Sample · WishCo Buyback Desk')
        save(STATE, st)
        return
    if st.get('paused') or now.hour >= 21 or now.hour < 8:
        save(STATE, st)
        return
    acts, ests = st.setdefault('act', {}), st.setdefault('est', {})
    for b in tenders(L, today):
        i = str(b.get('id'))
        lb, op, cl = pd(b.get('lastBuy')), pd(b.get('open')), pd(b.get('close'))
        r = build(b, st, today, None, syms)
        if not r:
            continue
        act, ests[i] = r[4], round(r[5], 1)
        due = []
        if '%s|new' % i not in st['sent']:
            due.append(('%s|new' % i, 'New tender buyback'))
        prev = acts.get(i)
        if prev and prev != act:
            due.append(('%s|act|%s|%s' % (i, act, today), 'Action changed: %s → %s' % (prev.title(), act.title())))
        acts[i] = act
        if now.hour >= 10:
            if lb and today == lb - datetime.timedelta(days=2) and act != 'AVOID':
                due.append(('%s|buy' % i, 'Last chance to buy in 2 days'))
            if op and today == op:
                due.append(('%s|open' % i, 'Tender window opens today'))
            if cl and today == cl - datetime.timedelta(days=1):
                due.append(('%s|close' % i, 'Tender closes tomorrow'))
        if lb and today <= lb and r[2] and r[3] <= r[2] and act != 'AVOID':
            due.append(('%s|cheap' % i, 'Price below the buy-up-to level · buying window'))
        due = [(k, e) for k, e in due if k not in st['sent']]
        if not due:
            continue
        card(st, b, today, None, syms, ' · '.join(e for _, e in due))
        for k, _ in due:
            st['sent'][k] = now.isoformat()
    # real acceptance results -> history (sharpens the model) + one message
    hist = load(HIST, {'rows': []})
    have = {r.get('id') for r in hist['rows'] if r.get('id')}
    for b in L:
        ac = pd(b.get('accept'))
        i = str(b.get('id'))
        if b.get('type') != 'tender' or not ac or ac > today or (today - ac).days > 25 or i in have or '%s|result' % i in st['sent']:
            continue
        acc = fetch_result(b['name'])
        if acc is None:
            continue
        rs = b.get('ratioS')
        pre = None
        sym = symbol(b['name'], syms)
        if sym:
            pc = price_check(history(sym), pd(b.get('record')) or today, pd(b.get('record')), None)
            pre = pc['pre'][1] if pc and pc.get('pre') else None
        hist['rows'].insert(0, {'id': i, 'name': b['name'], 'price': b.get('price'), 'pre': pre, 'pct': b.get('pct'), 'ent': rs,
                                'reserved': b.get('sharesS'), 'tendered': None, 'acc': acc, 'promoters': None, 'record': b.get('record'),
                                'src': 'ipoguru.in (auto %s)' % today})
        save(HIST, hist)
        e = ests.get(i)
        msg = '📊 <b>Result · %s</b>\nSmall shareholders accepted: <b>%.2f%%</b>%s%s\nSaved to the WishCo model.' % (
            esc(b['name']), acc, ('\nWishCo estimate was %.1f%% (%s)' % (e, 'close' if abs(math.log(max(acc, 0.1) / e)) < math.log(1.5) else 'missed')) if e else '',
            ('\nSure ratio was %.1f%%' % (rs[0] / rs[1] * 100)) if rs else '')
        for chat in st['chats']:
            send(chat, msg)
        st['sent']['%s|result' % i] = now.isoformat()
    save(STATE, st)


if __name__ == '__main__':
    main()
