import sys, json
sys.path.insert(0,'.')
from race2 import run_engine2, BARS_A, BARS_B
from sim import PoolState, sell_fill_pool, buy_fill_pool, value
# recompute equity curve + maxDD for candidate + neighbours by re-running engine logic via run_engine2 is DD-bugged; patch: replicate with equity tracking
from race2 import Engine2
def run_dd(bars, p):
    closes=[b['c'] for b in bars]
    e=Engine2(p); fees=0; peak=1_000_000_000; max_dd=0.0; eqs=[]
    n=len(bars)
    for k in range(n-1):
        e.update_peaks(k, closes)
        orders=e.decide(k, closes)
        if orders:
            pool=PoolState(bars[k+1]['od']); op=bars[k+1]['o']; spent=0
            for o in orders:
                if o[0]=='buy':
                    notional=min(o[1], e.cash-spent)
                    if notional<1_000_000: continue
                    price,sp,fee,q=buy_fill_pool(notional,op,pool)
                    if (price-closes[k])*10000//closes[k]>300: continue
                    e.cash-=notional; spent+=notional
                    e.lots.append({'qty':q,'buy_px':price,'peak_px':price,'bar':k}); fees+=fee; e.trades+=1; e.last_buy_bar=k
                else:
                    idx=o[1]
                    if idx>=len(e.lots): continue
                    lot=e.lots.pop(idx)
                    price,gross,fee,proceeds=sell_fill_pool(lot['qty'],op,pool)
                    if (closes[k]-price)*10000//closes[k]>300: e.lots.insert(idx,lot); continue
                    e.cash+=proceeds; fees+=fee; e.trades+=1
        eq=e.cash+value(sum(l['qty'] for l in e.lots), closes[k])
        eqs.append(eq); peak=max(peak,eq); max_dd=max(max_dd,(peak-eq)/peak)
    if e.lots:
        pool=PoolState(bars[-1]['cd']); q=sum(l['qty'] for l in e.lots)
        price,gross,fee,proceeds=sell_fill_pool(q,closes[-1],pool); e.cash+=proceeds; fees+=fee
    return {'net':(e.cash-1_000_000_000)/1e6,'trades':e.trades,'fees':fees/1e6,'max_dd':max_dd}
base = dict(w=60, dip1=80, leg=30, tp=40, arm=30, trail=30, stop=100000,
            maxhold=720, maxlots=20, cooldown=1, regime_cut=150,
            range_boost=1, loss_limit=100, lock=None, slice_qty=125000)
cands = {
 'CHOSEN dip80/tp40/w60/leg30/sq125k': base,
 'n1 dip70': dict(base,dip1=70),
 'n2 dip90': dict(base,dip1=90),
 'n3 tp30': dict(base,tp=30),
 'n4 tp50': dict(base,tp=50),
 'n5 w120': dict(base,w=120),
 'n6 leg60': dict(base,leg=60),
 'n7 sq83333': dict(base,slice_qty=83333),
 'n8 sq100k': dict(base,slice_qty=100000),
 'n9 maxhold360': dict(base,maxhold=360),
 'n10 tot-leader dip40/tp80/w120/rb2': dict(base,dip1=40,tp=80,w=120,leg=30,range_boost=2),
}
for name,p in cands.items():
    ra=run_dd(BARS_A,p); rb=run_dd(BARS_B,p)
    print('%-34s A $%6.2f dd %.4f tr %d | B $%6.2f dd %.4f tr %d | tot $%6.2f min $%6.2f' % (
        name, ra['net'],ra['max_dd'],ra['trades'], rb['net'],rb['max_dd'],rb['trades'], ra['net']+rb['net'], min(ra['net'],rb['net'])))
