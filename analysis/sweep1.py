import sys, json, itertools
sys.path.insert(0,'.')
from race3 import run_range, BARS_A, BARS_B
best=[]
for W,MX,K,sq,db,mdd in itertools.product([120,240,480,720],[10,20,30],[1,2,4],[50000,83333],[0,1,2],[0,30,60]):
    ra=run_range(BARS_A,W,MX,K,sq,db,mdd); rb=run_range(BARS_B,W,MX,K,sq,db,mdd)
    best.append((ra['net_usd']+rb['net_usd'], ra['net_usd'], rb['net_usd'], min(ra['net_usd'],rb['net_usd']), ra['trades']+rb['trades'], W,MX,K,sq,db,mdd))
best.sort(reverse=True)
json.dump(best, open('grid6_range.json','w'))
for r in best[:12]: print('tot $%7.2f A $%7.2f B $%7.2f min $%7.2f tr %d W=%d MX=%d K=%d sq=%d db=%d mdd=%d'%r)
