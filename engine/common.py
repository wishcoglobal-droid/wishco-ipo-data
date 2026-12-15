"""Shared helpers. Standard library only."""
import gzip, json, re, urllib.request, datetime, os

UA = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36',
    'Accept': 'text/html,application/json;q=0.9,*/*;q=0.8',
    'Accept-Language': 'en-IN,en;q=0.9',
    'Accept-Encoding': 'gzip',
}
IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))


# 15 Dec 2026 (owner OK 16:35): Chittorgarh sits behind Cloudflare and today answered with 522 errors and
# 301 redirect loops (a cookie set on the redirect is needed to get through). For that site only, fetch with a
# cookie jar and retry a few times (12 s limit per read); when it keeps failing or hangs, it is skipped for the rest
# of the run so the other data steps are not held up.
# Every other site is read exactly as before.
import http.cookiejar, time, urllib.error
_JAR = http.cookiejar.CookieJar()
_CG_OPENER = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(_JAR))
_CG_FAILS = [0]
_RETRY_CODES = (301, 302, 403, 429, 500, 502, 503, 520, 521, 522, 523, 524)


def _read(r):
    b = r.read()
    if r.headers.get('Content-Encoding') == 'gzip':
        b = gzip.decompress(b)
    return b.decode('utf-8', 'replace')


def get(url, headers=None, timeout=25):
    h = dict(UA); h.update(headers or {})
    if 'chittorgarh.com' not in url:
        req = urllib.request.Request(url, headers=h)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return _read(r)
    if _CG_FAILS[0] >= 4:
        raise urllib.error.URLError('Chittorgarh skipped for this run (not answering)')
    tries = 1 if _CG_FAILS[0] >= 2 else 3
    for i in range(tries):
        try:
            with _CG_OPENER.open(urllib.request.Request(url, headers=h), timeout=min(timeout, 12)) as r:
                _CG_FAILS[0] = 0
                return _read(r)
        except urllib.error.HTTPError as e:
            if e.code not in _RETRY_CODES or i == tries - 1:
                _CG_FAILS[0] += 1
                raise
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            _CG_FAILS[0] += 2          # a hanging site is not retried; two hangs and the site is skipped for this run
            raise
        time.sleep(3 * (i + 1))


def rows(html):
    """HTML tables -> list of rows (list of cell texts)."""
    h = re.sub(r'(?is)<script.*?</script>|<style.*?</style>', '', html)
    h = re.sub(r'(?i)</(td|th)>', '\x01', h)
    h = re.sub(r'(?i)</tr>', '\x02', h)
    h = re.sub(r'(?i)<br\s*/?>', ' ', h)
    h = re.sub(r'<[^>]+>', '', h).replace('&nbsp;', ' ').replace('&amp;', '&')
    out = []
    for r in h.split('\x02'):
        c = [re.sub(r'\s+', ' ', x).strip() for x in r.split('\x01')]
        c = [x for x in c if x != '']
        if len(c) > 1:
            out.append(c)
    return out


def num(s):
    if s is None:
        return None
    t = re.sub(r'[,₹\s%+]', '', str(s)).replace('−', '-').replace('–', '-')
    try:
        v = float(t)
    except ValueError:
        return None
    return v if v == v and abs(v) != float('inf') else None


def now_ist():
    return datetime.datetime.now(IST)


def stamp():
    return now_ist().strftime('%d %b %Y, %H:%M') + ' IST'


def r2(v):
    return round(v * 100) / 100


def load(path, default):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return default


def save(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write('\n')
