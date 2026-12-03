import sys, os, json, re, html
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'engine'))
import plancard as PC
from common import get, rows
L = [i for i in json.load(open('data/ipos.json'))['ipos'] if i.get('status') in ('open', 'upcoming')]
out = []
for i in L:
    d = PC.parse_detail(i['url']) if i.get('url') else {}
    post = None
    try:
        p = get(i['url'])
        for r in rows(p):
            if html.unescape(r[0]).strip().lower().startswith('share holding post issue'):
                m = re.search(r'[\d,]+', r[1]); post = float(m.group(0).replace(',', '')) if m else None
    except Exception as e:
        print('ERR', i['name'], e)
    out.append({'n': i['name'], 'b': i.get('board'), 'st': i.get('status'), 'o': i.get('open'), 'c': i.get('close'), 'hi': i.get('high'),
                'gmp': i.get('gmp'), 'iss': (i.get('det') or {}).get('issue_cr'), 'fresh': d.get('fresh'), 'post': post,
                'x': (d.get('sub', {}).get('t') or [None, None, None])[2], 'bid': (d.get('bid') or [None, None, None])[1]})
print('JSON' + json.dumps(out))
