"""Swing Catcher: few LARGE round trips on deep dips, legs + stabilization, full size.
Evaluated on BOTH 24h windows."""
import json, sys, itertools
sys.path.insert(0, '/home/hatch/workspace/makefun/btc-race-24h-20261202-1800-v1/analysis')
from sim import PoolState, sell_fill_pool, buy_fill_pool, value
from race2 import BARS_A, BARS_B

def bps(a, b):
    return (a - b) * 10000 // b

def run_swing(bars, p):
    closes = [b['c'] for b in bars]
    cash = 1_000_000_000
    lots = []  # dicts qty, buy_px, peak_px, bar
    trades = 0; fees = 0
    last_buy = -10**9; last_sell = -10**9
    trips = 0
    n = len(bars)
    for k in range(n - 1):
        c = closes[k]
        # update peaks
        for lot in lots:
            if c > lot['peak_px']:
                lot['peak_px'] = c
        # --- exits ---
        sell_idx = []
        for idx, lot in enumerate(lots):
            gain = bps(c, lot['buy_px'])
            peak_gain = bps(lot['peak_px'], lot['buy_px'])
            if gain >= p['tp']:
                sell_idx.append(idx)
            elif peak_gain >= p['arm'] and bps(c, lot['peak_px']) <= -p['trail']:
                sell_idx.append(idx)
            elif gain <= -p['stop']:
                sell_idx.append(idx)
            elif k - lot['bar'] >= p['maxhold']:
                sell_idx.append(idx)
        # --- entries ---
        W = p['w']
        seg = closes[max(0, k - W + 1):k + 1]
        hi = max(seg); dd = bps(hi, c)
        ret5 = bps(c, closes[k - 5]) if k >= 5 else 0
        ret240 = bps(c, closes[k - 240]) if k >= 240 else 0
        buys = 0
        if (trips < p['max_trips'] and k - last_sell >= p['recool']
                and len(lots) + buys < p['maxlots']
                and k - last_buy >= p['cooldown']):
            # legs: leg j needs dd >= dip1 + j*leg; stabilization gate on first leg
            j = len(lots)
            while len(lots) + buys < p['maxlots'] and k - last_buy >= p['cooldown']:
                need = p['dip1'] + (len(lots) + buys) * p['leg']
                if dd < need:
                    break
                if buys == 0 and len(lots) == 0 and p['stab'] and ret5 < -p['stab']:
                    break
                buys += 1
                if buys >= p['legs_per_bar']:
                    break
        if trades == 0 and k >= 1380 and not lots and buys == 0:
            buys = 1
        orders = []
        for _ in range(buys):
            notional = p['slice_qty'] * c // 10**7
            if notional < 1_000_000:
                notional = 1_000_000
            spent = sum(o[1] for o in orders if o[0] == 'buy')
            if cash - spent < notional:
                break
            orders.append(('buy', notional))
        for idx in sorted(sell_idx, reverse=True):
            orders.append(('sell', idx))
        if orders:
            pool = PoolState(bars[k + 1]['od'])
            op = bars[k + 1]['o']
            spent = 0
            for o in orders:
                if o[0] == 'buy':
                    notional = min(o[1], cash - spent)
                    if notional < 1_000_000:
                        continue
                    price, sp, fee, q = buy_fill_pool(notional, op, pool)
                    if (price - c) * 10000 // c > 300:
                        continue
                    cash -= notional; spent += notional
                    lots.append({'qty': q, 'buy_px': price, 'peak_px': price, 'bar': k})
                    fees += fee; trades += 1; last_buy = k
                else:
                    idx = o[1]
                    if idx >= len(lots):
                        continue
                    lot = lots.pop(idx)
                    price, gross, fee, proceeds = sell_fill_pool(lot['qty'], op, pool)
                    if (c - price) * 10000 // c > 300:
                        lots.insert(idx, lot); continue
                    cash += proceeds; fees += fee; trades += 1; last_sell = k
                    if not lots:
                        trips += 1
    if lots:
        pool = PoolState(bars[-1]['cd'])
        q = sum(l['qty'] for l in lots)
        price, gross, fee, proceeds = sell_fill_pool(q, closes[-1], pool)
        cash += proceeds; fees += fee
        lots = []
    return {'net_usd': (cash - 1_000_000_000) / 1e6, 'trades': trades, 'fees_usd': fees / 1e6}

BASE4 = dict(w=240, dip1=150, leg=50, tp=150, arm=100, trail=80, stop=300,
             maxhold=720, maxlots=10, slice_qty=166667, cooldown=1,
             legs_per_bar=5, max_trips=3, recool=60, stab=10)

if __name__ == '__main__':
    for name, bars in [('1202-falling', BARS_A), ('1201-rising', BARS_B)]:
        r = run_swing(bars, BASE4)
        print('%s BASE4: net $%.2f trades %d fees $%.2f' % (name, r['net_usd'], r['trades'], r['fees_usd']))
    best = []
    for dip1, tp, stop in itertools.product([120, 150, 200], [100, 150, 200], [200, 300, 500]):
        p = dict(BASE4, dip1=dip1, tp=tp, stop=stop)
        ra = run_swing(BARS_A, p); rb = run_swing(BARS_B, p)
        best.append((ra['net_usd'] + rb['net_usd'], ra['net_usd'], rb['net_usd'],
                     ra['trades'] + rb['trades'], dip1, tp, stop))
    best.sort(reverse=True)
    print('--- grid dip/tp/stop ---')
    for row in best[:10]:
        print('tot $%7.2f  A $%7.2f B $%7.2f trades %3d  dip=%d tp=%d stop=%d' % row)
