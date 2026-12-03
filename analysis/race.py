"""Causal race-engine backtest: dip-rider scalper family, exact integer fills.
Engine decides on bar k from closes[0..k]; fills at bar k+1 open (pool walked).
"""
import json, sys, itertools
sys.path.insert(0, '/home/hatch/workspace/makefun/btc-race-24h-20261202-1800-v1/analysis')
from sim import load_bars, PoolState, buy_fill_pool, sell_fill_pool, value

BARS = load_bars()
CLOSES = [b['c'] for b in BARS]  # int price units 1e5=$1

def bps(a, b):
    return (a - b) * 10000 // b  # (a-b)/b in bps, ints

class Engine:
    def __init__(self, p):
        self.p = p
        self.cash = 1_000_000_000
        self.lots = []  # dicts: qty, buy_px, peak_px, bar
        self.trades = 0
        self.last_buy_bar = -10**9
        self.last_sell_bar = -10**9
    def decide(self, k):
        """returns list of orders: ('buy', notional_u) / ('sell', lot_index)."""
        p = self.p
        closes = CLOSES
        c = closes[k]
        orders = []
        # --- exits first (per lot) ---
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
            elif k - lot['bar'] >= p['maxhold'] and gain < p['hold_min']:
                sell_idx.append(idx)
        # --- entries ---
        W = p['w']
        hi = max(closes[max(0, k - W + 1):k + 1])
        dd = bps(hi, c)  # positive when below high
        ret30 = bps(c, closes[k - 30]) if k >= 30 else 0
        ret240 = bps(c, closes[k - 240]) if k >= 240 else 0
        n = len(self.lots)
        buys = 0
        # regime filter: skip new buys when 240m trend deeply negative
        if ret240 >= -p['regime_cut']:
            # dip legs: lot j (0-based) needs dd >= dip1 + j*leg
            while n + buys < p['maxlots'] and k - self.last_buy_bar >= p['cooldown']:
                need = p['dip1'] + (n + buys) * p['leg']
                if dd >= need:
                    buys += 1
                else:
                    break
            # momentum fallback (only when flat)
            if buys == 0 and n == 0 and p['mom_lo'] <= ret30 <= p['mom_hi'] and ret240 >= 0:
                buys = 1
        # last resort
        if self.trades == 0 and k >= 1380 and n == 0 and buys == 0:
            buys = 1
        # size buys: $50 notional each (target qty 83333 at $60k -> compute from close)
        for _ in range(buys):
            notional = 83333 * c // 10**7  # micro-USDC ≈ $50
            if notional < 1_000_000:
                notional = 1_000_000
            if self.cash - sum(o[1] for o in orders if o[0] == 'buy') < notional:
                break
            orders.append(('buy', notional))
        for idx in sorted(sell_idx, reverse=True):
            orders.append(('sell', idx))
        return orders
    def update_peaks(self, k):
        c = CLOSES[k]
        for lot in self.lots:
            if c > lot['peak_px']:
                lot['peak_px'] = c

def run_engine(bars, closes, p, start=0, end=None):
    """Run engine on bars[start:end] standalone (fresh $1000). Returns metrics."""
    global CLOSES
    old = CLOSES
    CLOSES = closes
    e = Engine(p)
    n = len(closes) if end is None else end
    end = n if end is None else end
    cash = 1_000_000_000
    e.cash = cash
    fees = 0
    peak = cash; max_dd = 0.0
    for k in range(start, end - 1):
        e.update_peaks(k)
        orders = e.decide(k)
        if orders:
            pool = PoolState(bars[k + 1]['od'])
            op = bars[k + 1]['o']
            # sells' proceeds do NOT fund same-reply buys: track cash pre-sell
            cash_now = e.cash
            spent = 0
            # process sells first in accounting (but pool order = reply order: buys first as decided)
            # reply order: buys then sells (decide appends buys first)
            for o in orders:
                if o[0] == 'buy':
                    notional = min(o[1], cash_now - spent)
                    if notional < 1_000_000:
                        continue
                    # slippage check vs close k
                    price, spend_, fee, q = buy_fill_pool(notional, op, pool)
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
                    e.last_sell_bar = k
        eq = e.cash + value(sum(l['qty'] for l in e.lots), closes[k])
        peak = max(peak, eq)
        max_dd = max(max_dd, (peak - eq) / peak if peak else 0)
    # flatten at last close
    if e.lots:
        pool = PoolState(bars[end - 1]['cd'])
        q = sum(l['qty'] for l in e.lots)
        price, gross, fee, proceeds = sell_fill_pool(q, closes[end - 1], pool)
        e.cash += proceeds; fees += fee
        e.lots = []
    CLOSES = old
    return {'net_usd': (e.cash - 1_000_000_000) / 1e6, 'trades': e.trades,
            'fees_usd': fees / 1e6, 'max_dd': max_dd}

BASE = dict(w=60, dip1=50, leg=30, tp=80, arm=40, trail=40, stop=150,
            maxhold=360, hold_min=0, maxlots=20, cooldown=3,
            mom_lo=40, mom_hi=150, regime_cut=300)

if __name__ == '__main__':
    r = run_engine(BARS, CLOSES, BASE)
    print('BASE v2-like: net $%.4f trades %d fees $%.2f maxDD %.4f' % (r['net_usd'], r['trades'], r['fees_usd'], r['max_dd']))
    # 4h blocks standalone
    for b in range(6):
        s, e2 = b * 240, (b + 1) * 240
        rb = run_engine(BARS[s:e2], CLOSES[s:e2], BASE)
        print('  block %d (bars %d-%d): net $%.2f trades %d' % (b, s, e2, rb['net_usd'], rb['trades']))
