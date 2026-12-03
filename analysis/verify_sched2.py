"""Execute a dp2 multi-lot schedule with EXACT integer fill math (FIFO lots, pool walked)."""
import json, sys
sys.path.insert(0, '/home/hatch/workspace/makefun/btc-race-24h-20261202-1800-v1/analysis')
from sim import load_bars, PoolState, buy_fill_pool, sell_fill_pool, value

def execute2(bars, sched, Q, start_cash=1_000_000_000):
    cash = start_cash
    lots = []
    trades = 0; fees = 0
    peak = start_cash; max_dd = 0.0
    n = len(bars)
    for k in range(n - 1):
        m = sched[k] if k < len(sched) else 0
        if m:
            pool = PoolState(bars[k + 1]['od'])
            op = bars[k + 1]['o']
            if m > 0:
                for _ in range(m):
                    N = Q * op // 10**7
                    for _ in range(4):
                        spend = N * 9996 // 10000
                        D = bars[k + 1]['od'] * 10**6
                        num = D * (D + spend * 10**6); den = D * D
                        price = op * 10002 * num // (10000 * den)
                        q = spend * 10**7 // price
                        if q <= 0: break
                        N = N * Q // q
                    if N < 1_000_000 or N > cash:
                        break
                    price, spend, fee, q = buy_fill_pool(N, op, pool)
                    if q <= 0:
                        break
                    cash -= N; lots.append(q); fees += fee; trades += 1
            else:
                for _ in range(-m):
                    if not lots:
                        break
                    q = lots.pop(0)
                    price, gross, fee, proceeds = sell_fill_pool(q, op, pool)
                    cash += proceeds; fees += fee; trades += 1
        eq = cash + value(sum(lots), bars[k]['c'])
        peak = max(peak, eq)
        max_dd = max(max_dd, (peak - eq) / peak if peak else 0)
    if lots:
        pool = PoolState(bars[-1]['cd'])
        q = sum(lots)
        price, gross, fee, proceeds = sell_fill_pool(q, bars[-1]['c'], pool)
        cash += proceeds; fees += fee
        lots = []
    return {'net_usd': (cash - start_cash) / 1e6, 'trades': trades,
            'fees_usd': fees / 1e6, 'max_dd': max_dd, 'final_cash': cash / 1e6}

if __name__ == '__main__':
    bars = load_bars()
    for fn in ['dp2_Q55555_K30.json', 'dp2_Q83333_K10.json', 'dp2_Q166667_K4.json']:
        d = json.load(open('/home/hatch/workspace/makefun/btc-race-24h-20261202-1800-v1/analysis/' + fn))
        r = execute2(bars, d['sched'], d['Q'])
        print('%s: DP $%.2f | EXACT $%.6f trades %d fees $%.4f maxDD %.6f' % (
            fn, d['net'], r['net_usd'], r['trades'], r['fees_usd'], r['max_dd']))
