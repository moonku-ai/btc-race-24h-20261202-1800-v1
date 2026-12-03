"""Exact-DP dev schedule search (float approx) for btc-race-24h-20261202-1800.
Fixed-qty lots Q; 1 lot action per bar; fills at next bar open vs o_depth.
All money in dollars, prices in dollars, depth in dollars, qty in 1e8=1 BTC units.
value_$ = qty * price_$ / 1e8. Pool math mirrors engine.ts (single hop).
"""
import json, sys
sys.path.insert(0, '/home/hatch/workspace/makefun/btc-race-24h-20261202-1800-v1/analysis')
from sim import load_bars

BARS = load_bars()
N = len(BARS)
Q = 166667          # qty units per lot (~$100 at $60k)
MAX_LOTS = 10
START_CASH = 1000.0  # dollars

def buy_notional_for_qty(qty, open_px, depth):
    N = qty * open_px / 1e8
    for _ in range(4):
        spend = N * 0.9996
        f = 1.0 + spend / depth
        price = open_px * 1.0002 * f
        q = spend * 1e8 / price
        if q <= 0:
            break
        N = N * qty / q
    return N

def buy_fill(qty, open_px, depth):
    N = buy_notional_for_qty(qty, open_px, depth)
    spend = N * 0.9996
    f = 1.0 + spend / depth
    price = open_px * 1.0002 * f
    q = spend * 1e8 / price
    return N, q, price

def sell_fill(qty, open_px, depth):
    v = qty * open_px / 1e8
    price = open_px * 0.9998 / (1.0 + v / depth)
    gross = qty * price / 1e8
    return gross * 0.9996, price

def flatten_value(nlots, close_px, depth):
    D = depth
    y = D
    total = 0.0
    for _ in range(nlots):
        v = Q * close_px / 1e8
        t = D * D + v * y
        price = close_px * 0.9998 * (y * y) / t
        gross = Q * price / 1e8
        total += gross * 0.9996
        y = D * D * y / t
    return total

def run_dp(max_lots=MAX_LOTS, q=Q):
    NEG = -1e18
    dp = [NEG] * (max_lots + 1)
    dp[0] = START_CASH
    prev = []
    for i in range(N - 1):
        o_next = BARS[i + 1]['o'] / 1e5
        d_next = BARS[i + 1]['od'] / 1e6
        ndp = [NEG] * (max_lots + 1)
        pr = [None] * (max_lots + 1)
        for n in range(max_lots + 1):
            cash = dp[n]
            if cash <= NEG / 2:
                continue
            if cash > ndp[n]:
                ndp[n] = cash; pr[n] = (n, '.')
            if n < max_lots:
                Nn, qr, _ = buy_fill(q, o_next, d_next)
                if cash >= Nn and Nn >= 1.0:
                    nc = cash - Nn
                    if nc > ndp[n + 1]:
                        ndp[n + 1] = nc; pr[n + 1] = (n, 'B')
            if n > 0:
                proc, _ = sell_fill(q, o_next, d_next)
                nc = cash + proc
                if nc > ndp[n - 1]:
                    ndp[n - 1] = nc; pr[n - 1] = (n, 'S')
        dp = ndp
        prev.append(pr)
    best_n, best_val = 0, NEG
    lc = BARS[-1]['c'] / 1e5
    lcd = BARS[-1]['cd'] / 1e6
    for n in range(max_lots + 1):
        if dp[n] <= NEG / 2:
            continue
        val = dp[n] + (flatten_value(n, lc, lcd) if n else 0.0)
        if val > best_val:
            best_val, best_n = val, n
    sched = ['.'] * (N - 1)
    n = best_n
    for i in range(N - 2, -1, -1):
        pn, act = prev[i][n]
        sched[i] = act
        n = pn
    return best_val, best_n, sched

if __name__ == '__main__':
    print('sanity buy:', buy_fill(Q, 60478.8, 875304.0))
    print('sanity sell:', sell_fill(Q, 60478.8, 875304.0))
    print('sanity sell +1%:', sell_fill(Q, 60478.8 * 1.01, 875304.0))
    val, n, sched = run_dp()
    net = val - START_CASH
    print('DP dev: final $%.2f net $%.2f (lots left %d) buys %d sells %d' % (val, net, n, sched.count('B'), sched.count('S')))
    json.dump({'net': net, 'lots_left': n, 'sched': ''.join(sched)}, open('/home/hatch/workspace/makefun/btc-race-24h-20261202-1800-v1/analysis/dp_sched.json', 'w'))
    print('saved dp_sched.json')
