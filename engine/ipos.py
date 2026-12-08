"""IPO list from the IPO Premium home page  ->  data/ipos.json
Table columns: Company Name, Type, GMP, Open, Close, Price Band, Listing Date.
If the page does not answer or the table is not found, the previous file is kept as it is.

GMP (8 Dec 2026): since 24 Nov 2026 IPO Premium's "GMP" column holds the expected LISTING PRICE
(issue price + premium), e.g. Encube 891 on price 657.  From now on every row carries:
  gmp      premium in ₹ (listing price - top of band; 0 when the site shows no premium)
  est      the site's figure as shown (expected listing price), for reference
  gmp_ig   Investorgain's premium in ₹ (check source; None = no figure, 0 = "₹--" no GMP)
  gmp_src, gmp_t, gmp_ig_t
so the app, the Telegram cards and the history all read one and the same GMP."""
import re, sys, os, html, datetime
sys.path.insert(0, os.path.dirname(__file__))
from common import get, rows, num, stamp, load, save, now_ist

OUT = os.path.join(os.path.dirname(__file__), '..', 'data', 'ipos.json')
URL = 'https://www.ipopremium.in/'


def day(s):
    try:
        return datetime.datetime.strptime(s.strip(), '%b %d, %Y').strftime('%Y-%m-%d')
    except Exception:
        return ''


def detail(page):
    """Lot size, category minimums, issue size and allotment / listing days from an IPO page."""
    rs = rows(page)
    if not rs:
        return None
    top = html.unescape(' '.join(rs[0]))
    d = {}
    m = re.search(r'Lot Size\s+([\d,]+)\s+shares', top)
    if m:
        d['lot'] = int(m.group(1).replace(',', ''))
    m = re.search(r'₹\s*([\d,.]+)\s*cr issue', top)
    if m:
        d['issue_cr'] = num(m.group(1))
    yr = now_ist().year
    for k, lab in (('allot', 'Allotment'), ('listing', 'Listing')):
        m = re.search(lab + r'\s+([A-Z][a-z]{2})\s+(\d{1,2})\b', top)
        if m:
            try:
                d[k] = datetime.datetime.strptime('%s %s %d' % (m.group(1), m.group(2), yr), '%b %d %Y').strftime('%Y-%m-%d')
            except Exception:
                pass
    mins = {}
    for r in rs:
        k = {'retail': 'r', 'individual': 'r', 'shni': 's', 'bhni': 'b'}.get(r[0].strip().lower())
        if k and len(r) >= 4:
            lots, sh, amt = num(r[1]), num(r[2]), num(html.unescape(r[3]))
            if lots and sh and amt:
                mins[k] = {'lots': int(lots), 'shares': int(sh), 'amount': amt, 'label': r[0].strip()}
    if mins:
        d['mins'] = mins
    return d or None


def is_price_column(out):
    """True when the list's GMP column holds listing prices (most values near or above the top price)."""
    v = [(x['raw'], x['high']) for x in out if x.get('raw') is not None and x.get('high')]
    if len(v) < 3:
        return True                        # the site's format since 24 Nov 2026
    near = sum(1 for g, h in v if g >= 0.8 * h)
    return near * 2 > len(v)


IG_URL = 'https://www.investorgain.com/report/live-ipo-gmp/331/'


def key(s):
    s = html.unescape(str(s or '')).lower().replace('&', ' and ')
    s = re.sub(r'\(.*?\)', ' ', s)
    s = re.sub(r'\b(limited|ltd|ipo|india|the|and)\b\.?', ' ', s)
    return re.sub(r'[^a-z0-9]', '', s)


def investorgain():
    """Investorgain live GMP table -> {name key: premium ₹ or 0 for "₹--"}.  {} if the page does not answer."""
    try:
        page = get(IG_URL, timeout=20)
    except Exception as e:
        print('Investorgain:', e)
        return {}
    m = re.search(r'(?is)<table.*?</table>', page)
    tb = m.group(0) if m else ''
    out = {}
    for tr in re.findall(r'(?is)<tr.*?</tr>', tb):
        def cell(lab):
            m = re.search(r'(?is)<td[^>]*data-label="' + lab + r'[^"]*"[^>]*>(.*?)</td>', tr)
            return m.group(1) if m else ''
        nm = re.search(r'(?is)<a[^>]*>(.*?)</a>', cell('Name'))
        if not nm:
            continue
        name = re.sub(r'\s+IPO$', '', re.sub(r'<[^>]+>', '', html.unescape(nm.group(1))).strip(), flags=re.I)
        g = cell('GMP')
        b = re.search(r'(?is)<b>\s*(-?[\d.,]+)\s*</b>', g)
        if b:
            out[key(name)] = num(b.group(1))
        elif re.search(r'--', re.sub(r'<[^>]+>', '', g)):
            out[key(name)] = 0.0
    print('Investorgain: %d rows' % len(out))
    return out


def main():
    old = load(OUT, {})
    try:
        page = get(URL)
    except Exception as e:
        old['log'] = ['IPO Premium: %s (old list kept)' % e]
        old['checked'] = stamp()
        save(OUT, old)
        print(old['log'][0])
        return
    links = {}
    for m in re.finditer(r'href="(https://www\.ipopremium\.in/view/ipo/(\d+)/[^"#?]*)"[^>]*>\s*(?:<[^>]+>\s*)*([^<]+)', page):
        links.setdefault(re.sub(r'\W+', '', html.unescape(m.group(3)).lower()), (m.group(2), m.group(1)))
    rs = rows(page)
    start = next((i for i, r in enumerate(rs) if r[:2] == ['Company Name', 'Type']), -1)
    out = []
    today = now_ist().strftime('%Y-%m-%d')
    if start >= 0:
        for r in rs[start + 1:]:
            if len(r) < 7 or r[1] not in ('SME', 'EQ'):
                continue
            full = html.unescape(r[0])
            m = re.match(r'^(.*?)\s*\(([^)]*)\)\s*$', full)
            name, where = (m.group(1).strip(), m.group(2).strip().upper()) if m else (full, '')
            band = [num(x) for x in re.split(r'[–-]', html.unescape(r[5]))]
            band = [x for x in band if x is not None]
            o, c, l = day(r[3]), day(r[4]), day(r[6])
            if not o or not c:
                continue
            st = 'upcoming' if today < o else 'open' if today <= c else 'closed' if (not l or today < l) else 'listed'
            lk = links.get(re.sub(r'\W+', '', full.lower())) or links.get(re.sub(r'\W+', '', name.lower())) or ('', '')
            out.append({'name': name, 'board': 'SME' if r[1] == 'SME' else 'Mainboard', 'exch': where,
                        'raw': num(r[2]), 'open': o, 'close': c, 'listing': l,
                        'low': band[0] if band else None, 'high': band[-1] if band else None,
                        'status': st, 'id': lk[0], 'url': lk[1]})
    # full details (lot size, minimum amounts, issue size, allotment day) from each upcoming / open IPO's own page.
    # A page is read again only after 55 minutes; if it does not answer, the earlier details are kept.
    prev = {x.get('id'): x for x in (old.get('ipos') or []) if x.get('id')}
    nowt = int(now_ist().timestamp())
    for x in out:
        if x['status'] not in ('upcoming', 'open') or not x['url']:
            continue
        o = prev.get(x['id']) or {}
        if o.get('det') and nowt - int(o.get('det_t') or 0) < 3300:
            x['det'], x['det_t'] = o['det'], o['det_t']
            continue
        try:
            d = detail(get(x['url']))
            if d:
                x['det'], x['det_t'] = d, nowt
            elif o.get('det'):
                x['det'], x['det_t'] = o['det'], o.get('det_t')
        except Exception as e:
            if o.get('det'):
                x['det'], x['det_t'] = o['det'], o.get('det_t')
    # GMP: one figure for everyone (see top of file)
    price_col = is_price_column(out)
    ig = investorgain()
    t = stamp()
    for x in out:
        raw, P = x.pop('raw'), x.get('high') or x.get('low')
        if raw is None or not P:
            x['gmp'] = None
        elif price_col:
            x['gmp'] = round(raw - P, 2) if raw > 0 else 0.0
            x['est'] = raw
        else:
            x['gmp'] = raw
        x['gmp_src'], x['gmp_t'] = 'IPO Premium', t
        k = key(x['name'])
        gi = ig.get(k)
        if gi is None:                            # "Oravel Stays Ltd. (OYO)" is "OYO" on Investorgain
            br = re.search(r'\(([^)]+)\)', x['name'])
            gi = ig.get(key(br.group(1))) if br and len(key(br.group(1))) >= 3 else None
        if gi is None:
            gi = next((v for kk, v in ig.items() if len(k) >= 6 and (kk.startswith(k) or k.startswith(kk)) and min(len(k), len(kk)) >= 6), None)
        if gi is not None:
            x['gmp_ig'], x['gmp_ig_t'] = gi, t
        if x['gmp'] is None and gi is not None:   # IPO Premium has no figure: use Investorgain
            x['gmp'], x['gmp_src'] = gi, 'Investorgain'
    if len(out) < 3:
        old['log'] = ['IPO Premium: table not found (old list kept)']
        old['checked'] = stamp()
        save(OUT, old)
        print(old['log'][0])
        return
    save(OUT, {'updated': stamp(), 'checked': stamp(), 'src': 'ipopremium.in', 'gmp_col': 'listing price' if price_col else 'premium',
               'ig_rows': len(ig), 'log': [], 'ipos': out})
    print('ipos: %d rows, %d open/upcoming' % (len(out), sum(1 for x in out if x['status'] in ('open', 'upcoming'))))


if __name__ == '__main__':
    main()
