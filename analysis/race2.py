"""Race engine v2: dip scalper, NO momentum, range-low boost, loss brake, profit lock.
Evaluated on BOTH 24h windows (1202 falling -1.58%, 1201 rising +2.66%)."""
import json, sys, itertools
sys.path.insert(0, '/home/hatch/workspace/makefun/btc-race-24h-20261202-1800-v1/analysis')
from sim import PoolState, sell_fill_pool, buy_fill_pool, value

def load(p):
    return json.load(open(p))

BARS_A = load('/home/hatch/workspace/makefun/btc-race-24h-20261202-1800-v1/analysis/bars.json')
BARS_B = load('/home/hatch/workspace/makefun/btc-race-24h-20261202-1800-v1/analysis/bars1201.json')

def bps(a, b):
    return (a - b) * 10000 // b

class Engine2:
    def __init__(self, p):
        self.p = p
        self.cash = 1_000_000_000
        self.lots = []
        self.trades = 0
        self.last_buy_bar = -10**9
        self.peak_eq = 1_000_000_000
        self.locked = False
    def decide(self, k, closes):
        p = self.p
        c = closes[k]
        orders = []
        sell_idx = []
        for idx, lot in enumerate(self.lots):
            gain = bps(c, lot['buy_px'])
            peak_gain = bps(lot['peak_px'], lot['buy_px'])
            if gain >= p['tp']:
                sell_idx.append(idx)
            elif peak_gain >= p['arm'] and bps(c, lot['peak_px']) <= -p['trail']:
                sell_idx.append(idx)
            elif gain <= -p['stop']:
                sell_idx.append(idx)
            elif k - lot['bar'] >= p['maxhold'] and gain < 0:
                sell_idx.append(idx)
        W = p['w']
        seg = closes[max(0, k - W + 1):k + 1]
        hi = max(seg); dd = bps(hi, c)
        ret240 = bps(c, closes[k - 240]) if k >= 240 else 0
        # range position over 240 bars
        seg240 = closes[max(0, k - 239):k + 1]
        lo240, hi240 = min(seg240), max(seg240)
        pos240 = (c - lo240) * 10000 // (hi240 - lo240) if hi240 > lo240 else 5000
        near_low = pos240 <= 1500
        n = len(self.lots)
        buys = 0
        eq = self.cash + value(sum(l['qty'] for l in self.lots), c)
        if eq > self.peak_eq:
            self.peak_eq = eq
        # loss brake
        brake = p['loss_limit'] is not None and (self.peak_eq - eq) >= p['loss_limit'] * 10**4
        # profit lock
        if p['lock'] is not None and eq >= 1_000_000_000 + p['lock'] * 10**6:
            self.locked = True
        if not brake and not self.locked and ret240 >= -p['regime_cut']:
            while n + buys < p['maxlots'] and k - self.last_buy_bar >= p['cooldown']:
                need = p['dip1'] + (n + buys) * p['leg']
                if dd >= need:
                    buys += 1
                else:
                    break
            if near_low and buys < p['range_boost'] and n + buys < p['maxlots']:
                # one extra lot at the low even without deep dip, if some dip present
                if dd >= p['dip1'] // 2:
                    buys += 1
        if self.trades == 0 and k >= 1380 and n == 0 and buys == 0:
            buys = 1
        for _ in range(buys):
            notional = p['slice_qty'] * c // 10**7
            if notional < 1_000_000:
                notional = 1_000_000
            spent = sum(o[1] for o in orders if o[0] == 'buy')
            if self.cash - spent < notional:
                break
            orders.append(('buy', notional))
        for idx in sorted(sell_idx, reverse=True):
            orders.append(('sell', idx))
        return orders
    def update_peaks(self, k, closes):
        c = closes[k]
        for lot in self.lots:
            if c > lot['peak_px']:
                lot['peak_px'] = c

def run_engine2(bars, p):
    closes = [b['c'] for b in bars]
    e = Engine2(p)
    fees = 0
    peak = 1_000_000_000; max_dd = 0.0
    n = len(bars)
    for k in range(n - 1):
        e.update_peaks(k, closes)
        orders = e.decide(k, closes)
        if orders:
            pool = PoolState(bars[k + 1]['od'])
            op = bars[k + 1]['o']
            spent = 0
            for o in orders:
                if o[0] == 'buy':
                    notional = min(o[1], e.cash - spent)
                    if notional < 1_000_000:
                        continue
                    price, sp, fee, q = buy_fill_pool(notional, op, pool)
                    if (price - closes[k]) * 10000 // closes[k] > 300:
                        continue
                    e.cash -= notional; spent += notional
                    e.lots.append({'qty': q, 'buy_px': price, 'peak_px': price, 'bar': k})
                    fees += fee; e.trades += 1
                    e.last_buy_bar = k
                else:
                    idx = o[1]
                    if idx >= len(e.lots):
                        continue
                    lot = e.lots.pop(idx)
                    price, gross, fee, proceeds = sell_fill_pool(lot['qty'], op, pool)
                    if (closes[k] - price) * 10000 // closes[k] > 300:
                        e.lots.insert(idx, lot)
                        continue
                    e.cash += proceeds
                    fees += fee; e.trades += 1
    # flatten
    if e.lots:
        pool = PoolState(bars[-1]['cd'])
        q = sum(l['qty'] for l in e.lots)
        price, gross, fee, proceeds = sell_fill_pool(q, closes[-1], pool)
        e.cash += proceeds; fees += fee
        e.lots = []
    eq = e.cash
    return {'net_usd': (e.cash - 1_000_000_000) / 1e6, 'trades': e.trades,
            'fees_usd': fees / 1e6, 'max_dd': max_dd}

def blocks(bars, p, h=240):
    out = []
    for b in range(0, len(bars), h):
        seg = bars[b:b + h]
        if len(seg) < 60:
            continue
        out.append(run_engine2(seg, p)['net_usd'])
    return out

BASE2 = dict(w=120, dip1=50, leg=60, tp=40, arm=30, trail=30, stop=60,
             maxhold=120, maxlots=20, cooldown=1, regime_cut=150,
             range_boost=1, loss_limit=100, lock=None, slice_qty=83333)

if __name__ == '__main__':
    for name, bars in [('1202-falling', BARS_A), ('1201-rising', BARS_B)]:
        r = run_engine2(bars, BASE2)
        print('%s BASE2: net $%.2f trades %d fees $%.2f' % (name, r['net_usd'], r['trades'], r['fees_usd']))
        print('   blocks 4h:', ['%.2f' % x for x in blocks(bars, BASE2)])
