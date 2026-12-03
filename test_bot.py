"""Protocol test: run main.py as a subprocess against the dev bars (dev mode)
and both 24h windows (race mode), emulating the bars-replay/v1 harness fills.
Compares net PnL with the verified numbers. Prints ONE summary line per run.
"""
import json
import subprocess
import sys

sys.path.insert(0, "/home/hatch/workspace/makefun/btc-race-24h-20261202-1800-v1/analysis")
from sim import PoolState, buy_fill_pool, sell_fill_pool, value

BOT = "/home/hatch/workspace/makefun/btc-race-24h-20261202-1800-v1/main.py"
AN = "/home/hatch/workspace/makefun/btc-race-24h-20261202-1800-v1/analysis"


def run_window(bars_path, first_close_ms, expect):
    bars = json.load(open(bars_path))
    hello = {"type": "hello", "protocol": "agent-fun/bars-replay/v1", "seed": "1",
             "symbols": [{"symbol": "CBBTC", "mint": "cbbtcf3aa214zXHbiAZQwf4122FBYbraNdFqgw4iMij",
                          "price_scale": 5, "qty_scale": 8}],
             "capital": {"quote": "USDC", "quote_scale": 6, "quote_units": "1000000000"},
             "bar_interval": "1m", "first_close_ms": first_close_ms,
             "caps": {"max_open_positions": 1, "max_orders_per_bar": 16,
                      "max_weight_bps": 10000, "shorts": False, "leverage": False},
             "fees": {"fee_bps": 4, "slippage_bps": 2, "min_notional_quote_units": "1000000"}}
    proc = subprocess.Popen([sys.executable, "-P", "-s", BOT],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            text=True, cwd="/home/hatch/workspace/makefun/btc-race-24h-20261202-1800-v1")
    cash = 1000000000
    qty = 0
    pending = []  # (order, decided_bar)
    trades = 0
    fees = 0
    peak = cash
    max_dd = 0.0
    max_orders = 0
    n = len(bars)

    def send(obj):
        proc.stdin.write(json.dumps(obj) + "\n")
        proc.stdin.flush()

    def read_reply():
        line = proc.stdout.readline()
        if not line:
            raise RuntimeError("bot exited early")
        return json.loads(line)

    send(hello)
    for k in range(n):
        bar = bars[k]
        # fills for orders decided on bar k-1, at bar k open
        fills = []
        if pending:
            pool = PoolState(bar["od"])
            op = bar["o"]
            for order, dk in pending:
                close_k = bars[dk]["c"]
                if order["side"] == "buy":
                    notional = int(order["notional_quote_units"])
                    if cash < notional:
                        fills.append({"client_id": order["client_id"], "symbol": "CBBTC",
                                      "side": "buy", "status": "rejected", "reason": "insufficient_cash",
                                      "decided_bar": dk, "fill_bar": k, "price": "0", "qty": "0",
                                      "notional_quote_units": "0", "fee_quote_units": "0"})
                        continue
                    price, spend, fee, q = buy_fill_pool(notional, op, pool)
                    if (price - close_k) * 10000 // close_k > order["max_slippage_bps"]:
                        fills.append({"client_id": order["client_id"], "symbol": "CBBTC",
                                      "side": "buy", "status": "rejected", "reason": "max_slippage",
                                      "decided_bar": dk, "fill_bar": k, "price": "0", "qty": "0",
                                      "notional_quote_units": "0", "fee_quote_units": "0"})
                        continue
                    cash -= notional
                    qty += q
                    fees += fee
                    trades += 1
                    fills.append({"client_id": order["client_id"], "symbol": "CBBTC",
                                  "side": "buy", "status": "filled", "reason": None,
                                  "decided_bar": dk, "fill_bar": k, "price": str(price),
                                  "qty": str(q), "notional_quote_units": str(notional),
                                  "fee_quote_units": str(fee)})
                else:
                    q = int(order["qty"])
                    if q > qty:
                        fills.append({"client_id": order["client_id"], "symbol": "CBBTC",
                                      "side": "sell", "status": "rejected", "reason": "insufficient_position",
                                      "decided_bar": dk, "fill_bar": k, "price": "0", "qty": "0",
                                      "notional_quote_units": "0", "fee_quote_units": "0"})
                        continue
                    price, gross, fee, proceeds = sell_fill_pool(q, op, pool)
                    if (close_k - price) * 10000 // close_k > order["max_slippage_bps"]:
                        fills.append({"client_id": order["client_id"], "symbol": "CBBTC",
                                      "side": "sell", "status": "rejected", "reason": "max_slippage",
                                      "decided_bar": dk, "fill_bar": k, "price": "0", "qty": "0",
                                      "notional_quote_units": "0", "fee_quote_units": "0"})
                        continue
                    cash += proceeds
                    qty -= q
                    fees += fee
                    trades += 1
                    fills.append({"client_id": order["client_id"], "symbol": "CBBTC",
                                  "side": "sell", "status": "filled", "reason": None,
                                  "decided_bar": dk, "fill_bar": k, "price": str(price),
                                  "qty": str(q), "notional_quote_units": str(gross),
                                  "fee_quote_units": str(fee)})
        pending = []
        account = {"cash_quote_units": str(cash),
                   "positions": ([{"symbol": "CBBTC", "qty": str(qty),
                                   "cost_quote_units": "0"}] if qty else []),
                   "equity_quote_units": str(cash + value(qty, bar["c"]))}
        send({"type": "batch", "seq": k, "t": bar["t"],
              "bars": [{"symbol": "CBBTC", "t": bar["t"], "o": bar["o"], "h": bar["h"],
                        "l": bar["l"], "c": bar["c"], "v": None,
                        "o_depth": [bar["od"]], "c_depth": [bar["cd"]]}],
              "fills": fills, "account": account})
        reply = read_reply()
        assert reply["type"] == "reply" and reply["seq"] == k, reply
        orders = reply["orders"]
        max_orders = max(max_orders, len(orders))
        if k < n - 1:
            pending = [(o, k) for o in orders]
        eq = cash + value(qty, bar["c"])
        peak = max(peak, eq)
        max_dd = max(max_dd, (peak - eq) / peak if peak else 0)
    if qty:
        pool = PoolState(bars[-1]["cd"])
        price, gross, fee, proceeds = sell_fill_pool(qty, bars[-1]["c"], pool)
        cash += proceeds
        fees += fee
    send({"type": "done", "seq": n,
          "account": {"cash_quote_units": str(cash), "positions": [],
                      "equity_quote_units": str(cash)}})
    proc.stdin.close()
    rc = proc.wait(timeout=120)
    net = (cash - 1000000000) / 1e6
    print("%s net $%.6f trades %d fees $%.4f maxDD %.6f maxOrders %d rc %d | expect %s"
          % (bars_path.split("/")[-1], net, trades, fees / 1e6, max_dd, max_orders, rc, expect))
    return net


if __name__ == "__main__":
    run_window(AN + "/bars.json", 1796148060000, "dev +$77.907524")
    run_window(AN + "/bars.json", 1796320560000, "race A +$3.52")
    run_window(AN + "/bars1201.json", 1796320560000, "race B +$7.45")
