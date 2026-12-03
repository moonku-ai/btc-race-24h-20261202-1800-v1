"""Range-target engine: target position = (1 - range_position) * MAXLOTS over W bars.
Buy low / sell high continuously, $50 slices, max K slices/bar."""
import json, sys
sys.path.insert(0, '/home/hatch/workspace/makefun/btc-race-24h-20261202-1800-v1/analysis')
from sim import PoolState, sell_fill_pool, buy_fill_pool, value
from race2 import BARS_A, BARS_B

def run_range(bars, W=240, MAXLOTS=20, K=2, slice_qty=83333, deadband=0, min_dd=0):
    closes = [b['c'] for b in bars]
    cash = 1_000_000_000
    lots = []  # qty FIFO
    trades = 0; fees = 0
    n = len(bars)
    for k in range(n - 1):
        seg = closes[max(0, k - W + 1):k + 1]
        lo, hi = min(seg), max(seg)
        if hi == lo:
            continue
        pos = (closes[k] - lo) * 10000 // (hi - lo)  # 0..10000
        target = (10000 - pos) * MAXLOTS // 10000
        # deadband: only trade if target differs by >= deadband lots
        cur = len(lots)
        diff = target - cur
        if abs(diff) < max(1, deadband):
            diff = 0
        if diff > 0 and min_dd:
            dd = (hi - closes[k]) * 10000 // hi
            if dd < min_dd:
                diff = 0
        m = max(-K, min(K, diff))
        if m == 0:
            continue
        pool = PoolState(bars[k + 1]['od'])
        op = bars[k + 1]['o']
        if m > 0:
            for _ in range(m):
                notional = slice_qty * closes[k] // 10**7
                if notional < 1_000_000 or cash < notional:
                    break
                price, sp, fee, q = buy_fill_pool(notional, op, pool)
                if (price - closes[k]) * 10000 // closes[k] > 300:
                    continue
                cash -= notional
                lots.append(q); fees += fee; trades += 1
        else:
            for _ in range(-m):
                if not lots:
                    break
                q = lots.pop(0)
                price, gross, fee, proceeds = sell_fill_pool(q, op, pool)
                if (closes[k] - price) * 10000 // closes[k] > 300:
                    lots.insert(0, q); continue
                cash += proceeds; fees += fee; trades += 1
    if lots:
        pool = PoolState(bars[-1]['cd'])
        q = sum(lots)
        price, gross, fee, proceeds = sell_fill_pool(q, closes[-1], pool)
        cash += proceeds; fees += fee
        lots = []
    return {'net_usd': (cash - 1_000_000_000) / 1e6, 'trades': trades, 'fees_usd': fees / 1e6}

if __name__ == '__main__':
    import itertools
    best = []
    for W, MX, K in itertools.product([120, 240, 480], [10, 20], [1, 2, 4]):
        ra = run_range(BARS_A, W, MX, K)
        rb = run_range(BARS_B, W, MX, K)
        tot = ra['net_usd'] + rb['net_usd']
        best.append((tot, ra['net_usd'], rb['net_usd'], ra['trades'] + rb['trades'], W, MX, K))
    best.sort(reverse=True)
    for row in best[:12]:
        print('tot $%7.2f  A $%7.2f B $%7.2f trades %4d  W=%d MAX=%d K=%d' % row)
