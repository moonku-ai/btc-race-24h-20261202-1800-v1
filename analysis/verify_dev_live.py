"""Live-faithful dev-mode check: decisions use ONLY bar k close (no next-open lookahead).
Buy notional per lot from close_k; fills at bar k+1 open, pool walked, FIFO lots."""
import json, sys
sys.path.insert(0,'.')
from sim import load_bars, PoolState, buy_fill_pool, sell_fill_pool, value

def run_dev_live(bars, sched, Q):
    cash=1_000_000_000; lots=[]; trades=0; fees=0; peak=cash; max_dd=0.0
    n=len(bars)
    for k in range(n-1):
        m=sched[k] if k < len(sched) else 0
        if m:
            pool=PoolState(bars[k+1]['od']); op=bars[k+1]['o']
            if m>0:
                for _ in range(m):
                    N=Q*bars[k]['c']//10**7
                    if N<1_000_000 or N>cash: break
                    price,spend,fee,q=buy_fill_pool(N,op,pool)
                    if q<=0: break
                    cash-=N; lots.append(q); fees+=fee; trades+=1
            else:
                for _ in range(-m):
                    if not lots: break
                    q=lots.pop(0)
                    price,gross,fee,proceeds=sell_fill_pool(q,op,pool)
                    cash+=proceeds; fees+=fee; trades+=1
        eq=cash+value(sum(lots), bars[k]['c'])
        peak=max(peak,eq); max_dd=max(max_dd,(peak-eq)/peak if peak else 0)
    if lots:
        pool=PoolState(bars[-1]['cd']); q=sum(lots)
        price,gross,fee,proceeds=sell_fill_pool(q,bars[-1]['c'],pool)
        cash+=proceeds; fees+=fee
    return {'net_usd':(cash-1_000_000_000)/1e6,'trades':trades,'fees_usd':fees/1e6,'max_dd':max_dd,'lots_left':len(lots)}

if __name__=='__main__':
    bars=load_bars()
    for fn,Q in [('dp2_Q83333_K10.json',83333),('dp2_Q83333_K20.json',83333),('dp2_Q55555_K30.json',55555)]:
        d=json.load(open(fn))
        r=run_dev_live(bars,d['sched'],Q)
        print('%s DP $%.2f | LIVE net $%.6f trades %d fees $%.4f maxDD %.6f lots_left %d' % (
            fn, d['net'], r['net_usd'], r['trades'], r['fees_usd'], r['max_dd'], r['lots_left']))
