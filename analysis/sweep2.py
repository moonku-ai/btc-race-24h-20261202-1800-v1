import sys, json, itertools
sys.path.insert(0,'.')
from race2 import run_engine2, BARS_A, BARS_B
base = dict(w=120, dip1=50, leg=60, tp=40, arm=30, trail=30, stop=60,
            maxhold=120, maxlots=20, cooldown=1, regime_cut=150,
            range_boost=1, loss_limit=100, lock=None, slice_qty=83333)
best=[]
# stage 1: dip/tp/stop/maxhold
for dip1,tp,stop,maxhold in itertools.product([40,60,80,100],[40,60,80,120],[60,100,200,100000],[60,120,240,720]):
    p=dict(base,dip1=dip1,tp=tp,stop=stop,maxhold=maxhold)
    ra=run_engine2(BARS_A,p); rb=run_engine2(BARS_B,p)
    best.append((ra['net_usd']+rb['net_usd'], ra['net_usd'], rb['net_usd'], min(ra['net_usd'],rb['net_usd']), ra['trades']+rb['trades'], dip1,tp,stop,maxhold))
best.sort(reverse=True)
json.dump(best, open('grid7_race2_s1.json','w'))
for r in best[:10]: print('tot $%7.2f A $%7.2f B $%7.2f min $%7.2f tr %d dip=%d tp=%d stop=%d mh=%d'%r)
