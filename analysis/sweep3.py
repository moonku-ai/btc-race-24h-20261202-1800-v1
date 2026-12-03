import sys, json, itertools
sys.path.insert(0,'.')
from race4 import run_swing, BASE4, BARS_A, BARS_B
best=[]
for dip1,tp,arm,trail in itertools.product([80,100,120,150,200],[80,100,150,200],[80,100,150],[40,60,80,120]):
    p=dict(BASE4,dip1=dip1,tp=tp,arm=arm,trail=trail)
    ra=run_swing(BARS_A,p); rb=run_swing(BARS_B,p)
    best.append((ra['net_usd']+rb['net_usd'], ra['net_usd'], rb['net_usd'], min(ra['net_usd'],rb['net_usd']), ra['trades']+rb['trades'], dip1,tp,arm,trail))
best.sort(reverse=True)
json.dump(best, open('grid8_race4_s1.json','w'))
for r in best[:10]: print('tot $%7.2f A $%7.2f B $%7.2f min $%7.2f tr %d dip=%d tp=%d arm=%d trail=%d'%r)
