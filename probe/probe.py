import sys, os, json
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'engine'))
import plancard as PC
from common import now_ist
ipos = json.load(open('data/ipos.json'))['ipos']
st = {'forms': 28, 'plan': 'b', 'rate': 9.0}
for n in ('matangi', 'integris', 'monomark', 'a j packaging'):
    i = next(x for x in ipos if n in x['name'].lower())
    d = PC.parse_detail(i['url'])
    print('=====', i['name'], json.dumps({k: (str(v) if k == 'refund' else v) for k, v in d.items()})[:900])
    print('hold', PC.hold_score(d))
    w = PC.work(i, d, st, now_ist())
    for c in w['cats']:
        print(' ', c['lab'], 'ea %.2f gross %.0f own %.0f int %.0f loan %.0f' % (c['ea'] or 0, c['gross'] or 0, c['own'] or 0, c['int'], c['loan'] or 0))
