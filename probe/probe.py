import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'engine'))
from common import get, rows
for u in ['https://www.chittorgarh.com/ipo_subscription/matangi-rubber-ipo/3136/',
          'https://www.chittorgarh.com/ipo_subscription/a-j-packaging-ipo/2978/']:
    p = get(u)
    print('=====', u, len(p))
    for r in rows(p)[:120]:
        print(' | '.join(r)[:220])
