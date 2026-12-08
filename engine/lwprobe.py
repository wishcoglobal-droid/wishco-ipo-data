"""One-off check: which live sources answer from GitHub for a listed symbol (IPO Listing Watch, 8 Dec 2026)."""
import sys, json, http.cookiejar, urllib.request, gzip
sym = sys.argv[1] if len(sys.argv) > 1 else 'AJPACK'
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36'
cj = http.cookiejar.CookieJar()
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
def g(u, ref='https://www.nseindia.com/'):
    r = urllib.request.Request(u, headers={'User-Agent': UA, 'Accept': '*/*', 'Accept-Language': 'en-US,en;q=0.9', 'Accept-Encoding': 'gzip', 'Referer': ref})
    with op.open(r, timeout=20) as x:
        b = x.read()
        if x.headers.get('Content-Encoding') == 'gzip': b = gzip.decompress(b)
        return x.status, b.decode('utf-8', 'replace')
for u in ['https://www.nseindia.com/', 'https://www.nseindia.com/get-quotes/equity?symbol=' + sym,
          'https://www.nseindia.com/api/quote-equity?symbol=' + sym,
          'https://www.nseindia.com/api/quote-equity?symbol=%s&section=trade_info' % sym,
          'https://www.nseindia.com/api/market-data-pre-open?key=SME',
          'https://query1.finance.yahoo.com/v8/finance/chart/%s.NS?range=1d&interval=1m' % sym]:
    try:
        s, t = g(u)
        print('OK', s, u, len(t)); print(t[:1500].replace('\n', ' ')); print('---')
    except Exception as e:
        print('FAIL', u, e)
