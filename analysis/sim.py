"""Exact simulator for bars-replay/v1, single symbol CBBTC, integer math mirroring
sim/bars/engine.ts (BarsPool single-hop, barsBuyFill, barsSellFill).
Units: cash/notional in micro-USDC (quote units, 1e6 = $1). Prices: 1e5 = $1.
qty: 1e8 = 1 BTC. value(q,p) = q*p//10**7.
"""
import json, math

FEE_BPS = 4
SLIP_BPS = 2
BPS = 10000

def load_bars(path='/home/hatch/workspace/makefun/btc-race-24h-20261202-1800-v1/analysis/bars.json'):
    return json.load(open(path))

def value(q, p):
    return q * p // 10**7

def buy_fill(notional, open_px, depth):
    """depth: raw USDC units (int). Returns (price, spend, fee, qty)."""
    spend = notional * (BPS - FEE_BPS) // BPS
    D = depth * 10**6
    # factor num/den = (D + spend*1e6)/D
    num = D * (D + spend * 10**6)
    den = D * D
    price = open_px * (BPS + SLIP_BPS) * num // (BPS * den)
    qty = spend * 10**7 // price
    return price, spend, notional - spend, qty

def sell_fill(qty, open_px, depth):
    D = depth * 10**6
    v = value(qty, open_px)
    # t = D^2 + v*1e6*D ; num=t ; den=D^2
    t = D * D + v * 10**6 * D
    slipped = open_px * (BPS - SLIP_BPS) * (D * D) // (BPS * t)
    price = slipped if slipped >= 1 else 1
    gross = value(qty, price)
    proceeds = gross * (BPS - FEE_BPS) // BPS
    return price, gross, gross - proceeds, proceeds

class PoolState:
    """Per-bar pool that moves with fills at one open (single hop)."""
    def __init__(self, depth):
        self.D = depth * 10**6  # yn (yd=1, kn=D^2, kd=1)
        self.yn = self.D
    def buy(self, spend):
        # factor = yn*(yn+spend*1e6)/D^2 ... careful: num=yn*yn2*kd, den=yd^2*kn
        # yn2 = yn + spend*1e6*yd = yn + spend*1e6
        yn2 = self.yn + spend * 10**6
        num = self.yn * yn2
        den = self.D * self.D
        self.yn = yn2
        return num, den
    def sell(self, v):
        # t = kn*yd + v*unit*yn*kd = D^2 + v*1e6*yn ; num=t*yd=t ; den=kd*yn^2=yn^2
        t = self.D * self.D + v * 10**6 * self.yn
        num = t
        den = self.yn * self.yn
        # after: yn_new = kn*yn / t = D^2 * yn / t
        self.yn = (self.D * self.D * self.yn) // t
        return num, den

def buy_fill_pool(notional, open_px, pool):
    spend = notional * (BPS - FEE_BPS) // BPS
    num, den = pool.buy(spend)
    price = open_px * (BPS + SLIP_BPS) * num // (BPS * den)
    qty = spend * 10**7 // price
    return price, spend, notional - spend, qty

def sell_fill_pool(qty, open_px, pool):
    v = value(qty, open_px)
    num, den = pool.sell(v)
    slipped = open_px * (BPS - SLIP_BPS) * den // (BPS * num)
    price = slipped if slipped >= 1 else 1
    gross = value(qty, price)
    proceeds = gross * (BPS - FEE_BPS) // BPS
    return price, gross, gross - proceeds, proceeds

def simulate(bars, actions, start_cash=1_000_000_000):
    """actions: dict bar_index -> list of ('buy', notional_u) or ('sell', qty_frac_of_position or qty).
    Orders decided on bar k fill at bar k+1 open. Actions on last bar rejected.
    For sells, pass qty as int, or 'all' for full position.
    Returns dict with net pnl (micro), trades, max_dd, fees, equity curve."""
    cash = start_cash
    qty = 0
    lots = []  # (qty,) FIFO for sell-all accounting (not needed for math)
    trades = 0
    fees = 0
    peak = start_cash
    max_dd = 0.0
    equity_curve = []
    n = len(bars)
    for k in range(n):
        # fills for orders decided on bar k-1 happen at bar k open; but simpler:
        # process actions[k] as decided on bar k -> fill at bar k+1 open.
        if k < n - 1 and k in actions:
            pool = PoolState(bars[k+1]['od'])
            op = bars[k+1]['o']
            for a in actions[k]:
                if a[0] == 'buy':
                    notional = min(a[1], cash)
                    if notional < 1_000_000:  # min $1
                        continue
                    price, spend, fee, q = buy_fill_pool(notional, op, pool)
                    if q <= 0:
                        continue
                    cash -= notional
                    qty += q
                    lots.append(q)
                    fees += fee
                    trades += 1
                elif a[0] == 'sell':
                    q = qty if a[1] == 'all' else min(a[1], qty)
                    if q <= 0:
                        continue
                    price, gross, fee, proceeds = sell_fill_pool(q, op, pool)
                    cash += proceeds
                    qty -= q
                    fees += fee
                    trades += 1
        eq = cash + value(qty, bars[k]['c'])
        equity_curve.append(eq)
        if eq > peak:
            peak = eq
        dd = (peak - eq) / peak if peak else 0
        if dd > max_dd:
            max_dd = dd
    # flatten at last close vs c_depth
    if qty > 0:
        pool = PoolState(bars[-1]['cd'])
        price, gross, fee, proceeds = sell_fill_pool(qty, bars[-1]['c'], pool)
        cash += proceeds
        fees += fee
        qty = 0
    net = cash - start_cash
    return {'net': net, 'net_usd': net / 1e6, 'trades': trades, 'fees': fees,
            'fees_usd': fees / 1e6, 'max_dd': max_dd, 'final_cash': cash,
            'equity_curve': equity_curve}

if __name__ == '__main__':
    bars = load_bars()
    # B&H: buy $1000 (all cash) on bar 0 -> fill bar 1 open; flatten at end
    r = simulate(bars, {0: [('buy', 1_000_000_000)]})
    print('B&H exact sim: net $%.6f trades %d fees $%.4f maxDD %.4f' % (r['net_usd'], r['trades'], r['fees_usd'], r['max_dd']))
    # hold cash
    r = simulate(bars, {})
    print('hold-cash: net $%.6f trades %d' % (r['net_usd'], r['trades']))
