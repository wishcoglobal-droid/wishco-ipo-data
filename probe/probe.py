import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'engine'))
from common import get, rows
for u in ['https://www.ipopremium.in/view/subscription', 'https://www.ipopremium.in/view/ipo/1454/matangi-rubber-ltd']:
    try:
        p = get(u)
    except Exception as e:
        print('ERR', u, e); continue
    print('=====', u, len(p))
    for r in rows(p)[:160]:
        print(' | '.join(r)[:200])
