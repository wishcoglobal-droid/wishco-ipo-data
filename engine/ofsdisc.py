"""WishCo IPO Desk -- retail discount in an exchange OFS (owner 9 Dec 2026: "how will we know if retail gets an extra discount?").

The seller states any retail discount in its OFS notice to the exchanges (filed the evening before day T), e.g.
"a discount of Rs 10 per share to Retail Investors" or "discount of 5% ... retail".  This module reads, for every
live OFS that has no discount yet:
  1 the BSE corporate announcements of that company (subject has "Offer for Sale"/"OFS") and the attached notice PDF
  2 the broker bulletin pages already used by ofs.py (text near the scrip)
and fills rec['rdisc'] ('10' = Rs 10 a share, '5%' = 5 per cent) with rdisc_src / rdisc_found.  A notice that says
nothing about a discount sets rdisc_checked only.  Nothing is guessed.
"""
import io, json, re, datetime
from common import get, stamp

RS = r'(?:rs\.?|inr|₹|rupees)\s*'
NUM = r'([0-9]+(?:\.[0-9]+)?)'
PATS = [
    re.compile(r'discount\s+of\s+' + RS + NUM + r'[^.]{0,220}?retail', re.I | re.S),
    re.compile(r'retail[^.]{0,220}?discount\s+of\s+' + RS + NUM, re.I | re.S),
    re.compile(r'discount\s+of\s+' + NUM + r'\s*(?:%|per\s*cent|percent)[^.]{0,220}?retail', re.I | re.S),
    re.compile(r'retail[^.]{0,220}?discount\s+of\s+' + NUM + r'\s*(?:%|per\s*cent|percent)', re.I | re.S),
    re.compile(r'retail[^.]{0,220}?' + RS + NUM + r'\s*(?:per\s+(?:equity\s+)?share\s+)?(?:as\s+)?discount', re.I | re.S),
]


def from_text(t):
    """'10' / '5%' / None from notice text."""
    t = re.sub(r'\s+', ' ', t or '')
    for i, p in enumerate(PATS):
        m = p.search(t)
        if m:
            v = m.group(1).rstrip('.')
            if float(v) <= 0:
                continue
            return v + '%' if i in (2, 3) else v
    return None


def pdf_text(b):
    try:
        from pypdf import PdfReader
        return '\n'.join((p.extract_text() or '') for p in PdfReader(io.BytesIO(b)).pages[:6])
    except Exception as e:
        print('ofsdisc: pdf text failed', e)
        return ''


def get_bytes(url, headers=None):
    import urllib.request
    from common import UA
    h = dict(UA); h.update(headers or {})
    with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=30) as r:
        return r.read()


BH = {'Referer': 'https://www.bseindia.com/', 'Origin': 'https://www.bseindia.com', 'Accept': 'application/json'}


def bse_notices(code, T):
    """[(subject, pdf_url)] of OFS announcements within 10 days before T."""
    d0 = (T - datetime.timedelta(days=10)).strftime('%Y%m%d')
    d1 = T.strftime('%Y%m%d')
    u = ('https://api.bseindia.com/BseIndiaAPI/api/AnnSubCategoryGetData/w?pageno=1&strCat=-1&strPrevDate=%s'
         '&strScrip=%s&strSearch=P&strToDate=%s&strType=C&subcategory=-1' % (d0, code, d1))
    try:
        j = json.loads(get(u, BH))
    except Exception as e:
        print('ofsdisc: bse list failed', code, e)
        return []
    out = []
    for a in j.get('Table') or []:
        sub = ' '.join(str(a.get(k) or '') for k in ('NEWSSUB', 'HEADLINE', 'SUBCATNAME'))
        if re.search(r'offer\s+for\s+sale|\bOFS\b', sub, re.I) and a.get('ATTACHMENTNAME'):
            out.append((sub, 'https://www.bseindia.com/xml-data/corpfiling/AttachLive/' + a['ATTACHMENTNAME']))
    return out


def check(rec, today, pday, pages=None):
    """Fill rec['rdisc'] from the notice if the seller gives one. Returns True when found now."""
    if rec.get('rdisc') or rec.get('status') == 'done':
        return False
    T = pday(rec.get('T'))
    if not T or today > (pday(rec.get('T1')) or T):
        return False
    last = rec.get('rdisc_checked')
    if last and (datetime.datetime.fromisoformat(last[:16]) > datetime.datetime.now() - datetime.timedelta(minutes=50)):
        return False
    rec['rdisc_checked'] = stamp()
    seen = []
    if rec.get('bse'):
        for sub, url in bse_notices(rec['bse'], T)[:4]:
            v = from_text(sub)
            if not v:
                try:
                    v = from_text(pdf_text(get_bytes(url, {'Referer': 'https://www.bseindia.com/'})))
                except Exception as e:
                    print('ofsdisc: pdf failed', url, e)
            seen.append(url)
            if v:
                rec.update(rdisc=v, rdisc_src=url, rdisc_found=stamp())
                print('ofsdisc: %s retail discount %s (%s)' % (rec['id'], v, url))
                return True
    sc = rec.get('nse') or rec.get('zscrip')
    for url, html in (pages or {}).items():
        if not sc:
            break
        txt = re.sub(r'<[^>]+>', ' ', html)
        for m in re.finditer(re.escape(sc), txt):
            v = from_text(txt[max(0, m.start() - 300): m.end() + 600])
            if v:
                rec.update(rdisc=v, rdisc_src=url, rdisc_found=stamp())
                print('ofsdisc: %s retail discount %s (%s)' % (rec['id'], v, url))
                return True
    if seen:
        rec['rdisc_notices'] = seen[:4]
    return False
