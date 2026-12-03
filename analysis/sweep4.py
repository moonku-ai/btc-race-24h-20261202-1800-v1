import sys, json, itertools
sys.path.insert(0,'.')
from race2 import run_engine2, blocks, BARS_A, BARS_B
base = dict(w=120, dip1=50, leg=60, tp=40, arm=30, trail=30, stop=60,
            maxhold=120, maxlots=20, cooldown=1, regime_cut=150,
            range_boost=1, loss_limit=100, lock=None, slice_qty=83333)
leaders = [
  dict(dip1=40,tp=80,stop=100000,maxhold=720),
  dict(dip1=60,tp=40,stop=100000,maxhold=720),
  dict(dip1=80,tp=40,stop=100000,maxhold=720),
  dict(dip1=40,tp=60,stop=100000,maxhold=720),
]
best=[]
for ld in leaders:
  for w,leg,regime,rb_,sq in itertools.product([60,120,240],[30,60,100],[100,150,300,100000],[0,1,2],[50000,83333,125000]):
    p=dict(base); p.update(ld); p.update(dict(w=w,leg=leg,regime_cut=regime,range_boost=rb_,slice_qty=sq))
    ra=run_engine2(BARS_A,p); rb=run_engine2(BARS_B,p)
    best.append((ra['net_usd']+rb['net_usd'], ra['net_usd'], rb['net_usd'], min(ra['net_usd'],rb['net_usd']), ra['trades']+rb['trades'],
                 ld['dip1'],ld['tp'],w,leg,regime,rb_,sq))
best.sort(reverse=True)
json.dump(best, open('grid9_race2_s2.json','w'))
for r in best[:12]: print('tot $%7.2f A $%7.2f B $%7.2f min $%7.2f tr %d dip=%d tp=%d w=%d leg=%d regime=%d rb=%d sq=%d'%r)
# robustness: 4h blocks for top 3 by min(A,B)
bym = sorted(best, key=lambda r: r[3], reverse=True)
print('--- top by min ---')
for r in bym[:5]:
    p=dict(base, dip1=r[5], tp=r[6], stop=100000, maxhold=720, w=r[7], leg=r[8], regime_cut=r[9], range_boost=r[10], slice_qty=r[11])
    print('min $%.2f tot $%.2f | A blocks %s | B blocks %s' % (r[3], r[0],
        ['%.2f'%x for x in blocks(BARS_A,p)], ['%.2f'%x for x in blocks(BARS_B,p)]))
