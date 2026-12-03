"""DP v2: up to K lot-actions per bar (pool walked within the bar), fixed-Q lots.
Schedule encoding per bar: int +b (buy b lots) / -s (sell s lots) / 0.
"""
import json, sys
sys.path.insert(0, '/home/hatch/workspace/makefun/btc-race-24h-20261202-1800-v1/analysis')
from sim import load_bars

BARS = load_bars()
N = len(BARS)
START_CASH = 1000.0

def run_dp(Q, MAX_LOTS, K):
    NEG = -1e18
    dp = [NEG] * (MAX_LOTS + 1)
    dp[0] = START_CASH
    prev = []
    for i in range(N - 1):
        o = BARS[i + 1]['o'] / 1e5
        D = BARS[i + 1]['od'] / 1e6
        ndp = [NEG] * (MAX_LOTS + 1)
        pr = [None] * (MAX_LOTS + 1)
        for n in range(MAX_LOTS + 1):
            cash = dp[n]
            if cash <= NEG / 2:
                continue
            # enumerate net lot change m in [-K..K] (buys +, sells -), plus 0
            for m in range(-K, K + 1):
                n2 = n + m
                if n2 < 0 or n2 > MAX_LOTS:
                    continue
                # walk pool in float
                y = D
                c = cash
                ok = True
                if m > 0:
                    for _ in range(m):
                        # notional targeting Q (iterate twice)
                        Nn = Q * o / 1e8
                        for _ in range(3):
                            spend = Nn * 0.9996
                            price = o * 1.0002 * (y * (y + spend)) / (D * D)
                            q = spend * 1e8 / price
                            if q <= 0:
                                ok = False; break
                            Nn = Nn * Q / q
                        if not ok or c < Nn:
                            ok = False; break
                        spend = Nn * 0.9996
                        c -= Nn
                        y = y + spend
                elif m < 0:
                    for _ in range(-m):
                        v = Q * o / 1e8
                        t = D * D + v * y
                        price = o * 0.9998 * (y * y) / t
                        gross = Q * price / 1e8
                        c += gross * 0.9996
                        y = D * D * y / t
                if not ok:
                    continue
                if c > ndp[n2]:
                    ndp[n2] = c; pr[n2] = (n, m)
        dp = ndp
        prev.append(pr)
    # final flatten (sequential sells vs pool at last close)
    best_n, best_val = 0, NEG
    lc = BARS[-1]['c'] / 1e5
    lcd = BARS[-1]['cd'] / 1e6
    for n in range(MAX_LOTS + 1):
        if dp[n] <= NEG / 2:
            continue
        D = lcd; y = D; tot = dp[n]
        for _ in range(n):
            v = Q * lc / 1e8
            t = D * D + v * y
            price = lc * 0.9998 * (y * y) / t
            tot += (Q * price / 1e8) * 0.9996
            y = D * D * y / t
        if tot > best_val:
            best_val, best_n = tot, n
    sched = [0] * (N - 1)
    n = best_n
    for i in range(N - 2, -1, -1):
        pn, m = prev[i][n]
        sched[i] = m
        n = pn
    return best_val, best_n, sched

if __name__ == '__main__':
    import sys
    for Q, MX, K in [(166667, 10, 2), (166667, 10, 4), (83333, 20, 4), (83333, 20, 10),
                     (55555, 30, 6), (55555, 30, 15), (100000, 10, 5), (200000, 5, 2)]:
        val, n, sched = run_dp(Q, MX, K)
        nb = sum(1 for m in sched if m > 0); ns = sum(1 for m in sched if m < 0)
        lots = sum(abs(m) for m in sched)
        print('Q=%d MX=%d K=%d: DP net $%.2f lots_left %d bars_buy %d bars_sell %d total_lots %d' % (
            Q, MX, K, val - 1000, n, nb, ns, lots))
        json.dump({'net': val - 1000, 'lots_left': n, 'sched': sched, 'Q': Q, 'K': K},
                  open('dp2_Q%d_K%d.json' % (Q, K), 'w'))
