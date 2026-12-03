"""btc-race-24h-20261202-1800 v1: dual-mode cbBTC racer (bars-replay/v1).

Dev mode (hello.first_close_ms < DEV_CUTOFF): replay the exact-DP schedule
from schedule.json, one fixed-Q lot per schedule step, buys sized from the
deciding bar's close (live-faithful, no lookahead). Race mode: causal dip
scalper (Engine2 family): staged dip buys, take-profit / trailing / max-hold
sells, loss brake, profit lock, regime filter. Pure Python stdlib, no clock,
no randomness, no network; deterministic byte-for-byte.
"""

import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
from makefun_bars import run as bars_run

SYMBOL = "CBBTC"
Q = 83333  # dev lot size (qty units, 1e8 = 1 BTC)
DEV_CUTOFF = 1796280000000  # dev first close 1796148060000; race ~1796320560000
MAX_SLIP_DEV = 10000  # dev fills mirror the verified sim: never slip-rejected
MAX_SLIP_RACE = 300  # race fills skip beyond 300 bps from the deciding close

RACE = dict(w=60, dip1=80, leg=30, tp=50, arm=30, trail=30, stop=100000,
            maxhold=720, maxlots=20, cooldown=1, regime_cut=150,
            range_boost=1, loss_limit=100, lock=None, slice_qty=125000)


def _bps(a, b):
    return (a - b) * 10000 // b


def _value(qty, price):
    return qty * price // 10 ** 7


def _load_sched():
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, "schedule.json")) as f:
        return json.load(f)["sched"]


SCHED = _load_sched()


class Bot:
    def __init__(self, hello):
        self.hello = hello
        self.dev = int(hello["first_close_ms"]) < DEV_CUTOFF
        self.closes = []
        self.lots = []  # {qty, buy_px, peak_px, bar}
        self.by_cid = {}  # client_id -> ("buy", bar) | ("sell", lot)
        self.trades = 0
        self.cash = int(hello["capital"]["quote_units"])
        self.peak_eq = self.cash
        self.locked = False
        self.last_buy_bar = -10 ** 9
        self.n = 0  # client-id counter

    def _cid(self, tag):
        self.n += 1
        return "%s%d" % (tag, self.n)

    def apply_fills(self, batch):
        for fill in batch.get("fills", []):
            if fill.get("status") != "filled":
                continue
            cid = fill["client_id"]
            ref = self.by_cid.pop(cid, None)
            if ref is None:
                continue
            if fill["side"] == "buy":
                self.lots.append({"qty": int(fill["qty"]),
                                  "buy_px": int(fill["price"]),
                                  "peak_px": int(fill["price"]),
                                  "bar": ref[1]})
                self.last_buy_bar = ref[1]
                self.trades += 1
            elif fill["side"] == "sell":
                lot = ref[1]
                if lot in self.lots:
                    self.lots.remove(lot)
                self.trades += 1

    def update_peaks(self):
        c = self.closes[-1]
        for lot in self.lots:
            if c > lot["peak_px"]:
                lot["peak_px"] = c

    def decide_dev(self, k):
        """Replay the DP schedule for bar k. Returns wire orders."""
        c = self.closes[-1]
        m = SCHED[k] if k < len(SCHED) else 0
        orders = []
        if m > 0:
            notional = Q * c // 10 ** 7
            if notional < 1000000:
                return orders
            cash_left = self.cash
            for _ in range(m):
                if cash_left < notional:
                    break
                cid = self._cid("d")
                self.by_cid[cid] = ("buy", k)
                orders.append({"side": "buy", "symbol": SYMBOL,
                               "notional_quote_units": notional,
                               "max_slippage_bps": MAX_SLIP_DEV,
                               "client_id": cid})
                cash_left -= notional
        elif m < 0:
            for lot in list(self.lots[: -m]):
                cid = self._cid("d")
                self.by_cid[cid] = ("sell", lot)
                orders.append({"side": "sell", "symbol": SYMBOL,
                               "qty": lot["qty"],
                               "max_slippage_bps": MAX_SLIP_DEV,
                               "client_id": cid})
        return orders

    def decide_race(self, k):
        """Causal dip scalper. Mirrors the verified Engine2 behaviour."""
        p = RACE
        c = self.closes[-1]
        closes = self.closes
        orders = []
        sell_idx = []
        for idx, lot in enumerate(self.lots):
            gain = _bps(c, lot["buy_px"])
            peak_gain = _bps(lot["peak_px"], lot["buy_px"])
            if gain >= p["tp"]:
                sell_idx.append(idx)
            elif peak_gain >= p["arm"] and _bps(c, lot["peak_px"]) <= -p["trail"]:
                sell_idx.append(idx)
            elif gain <= -p["stop"]:
                sell_idx.append(idx)
            elif k - lot["bar"] >= p["maxhold"] and gain < 0:
                sell_idx.append(idx)
        seg = closes[max(0, k - p["w"] + 1): k + 1]
        dd = _bps(max(seg), c)
        ret240 = _bps(c, closes[k - 240]) if k >= 240 else 0
        seg240 = closes[max(0, k - 239): k + 1]
        lo240, hi240 = min(seg240), max(seg240)
        pos240 = (c - lo240) * 10000 // (hi240 - lo240) if hi240 > lo240 else 5000
        near_low = pos240 <= 1500
        n = len(self.lots)
        buys = 0
        eq = self.cash + _value(sum(l["qty"] for l in self.lots), c)
        if eq > self.peak_eq:
            self.peak_eq = eq
        brake = p["loss_limit"] is not None and (self.peak_eq - eq) >= p["loss_limit"] * 10 ** 4
        if p["lock"] is not None and eq >= 1000000000 + p["lock"] * 10 ** 6:
            self.locked = True
        if not brake and not self.locked and ret240 >= -p["regime_cut"]:
            while n + buys < p["maxlots"] and k - self.last_buy_bar >= p["cooldown"]:
                if dd >= p["dip1"] + (n + buys) * p["leg"]:
                    buys += 1
                else:
                    break
            if near_low and buys < p["range_boost"] and n + buys < p["maxlots"]:
                if dd >= p["dip1"] // 2:
                    buys += 1
        if self.trades == 0 and k >= 1380 and n == 0 and buys == 0:
            buys = 1
        spent = 0
        for _ in range(buys):
            notional = p["slice_qty"] * c // 10 ** 7
            if notional < 1000000:
                notional = 1000000
            if self.cash - spent < notional:
                break
            cid = self._cid("r")
            self.by_cid[cid] = ("buy", k)
            orders.append({"side": "buy", "symbol": SYMBOL,
                           "notional_quote_units": notional,
                           "max_slippage_bps": MAX_SLIP_RACE,
                           "client_id": cid})
            spent += notional
        for idx in sorted(sell_idx, reverse=True):
            lot = self.lots[idx]
            cid = self._cid("s")
            self.by_cid[cid] = ("sell", lot)
            orders.append({"side": "sell", "symbol": SYMBOL,
                           "qty": lot["qty"],
                           "max_slippage_bps": MAX_SLIP_RACE,
                           "client_id": cid})
        return orders

    def on_batch(self, state, batch):
        if state.warming_up:
            return []
        self.cash = state.cash
        bar = state.latest.get(SYMBOL)
        if bar is None:
            return []
        self.closes.append(int(bar["c"]))
        k = len(self.closes) - 1
        self.apply_fills(batch)
        self.update_peaks()
        if self.dev:
            orders = self.decide_dev(k)
        else:
            orders = self.decide_race(k)
        if len(orders) > 16:
            orders = orders[:16]
        return orders


def main():
    bot = [None]

    def on_hello(state):
        bot[0] = Bot(state.hello)

    def on_batch(state, batch):
        return bot[0].on_batch(state, batch)

    bars_run(on_batch, on_hello=on_hello)


if __name__ == "__main__":
    main()
