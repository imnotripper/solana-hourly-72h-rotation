"""Protocol smoke test: feed synthetic hello/batches, check replies."""
import io
import json
import subprocess
import sys

SYMS = ["FARTCOIN", "JITOSOL", "POPCAT", "RAY", "SOL", "WETH", "WIF"]


def run_bot(bars_per_sym):
    hello = {
        "type": "hello", "protocol": "agent-fun/bars-replay/v1",
        "capital": {"quote_units": "10000000000", "quote_scale": 6},
        "symbols": [{"symbol": s, "qty_scale": 6, "price_scale": 6} for s in SYMS],
        "caps": {"max_weight_bps": 2500, "max_orders_per_bar": 16},
        "warmup_bars": 0, "seed": "1",
    }
    lines = [json.dumps(hello)]
    n = len(next(iter(bars_per_sym.values())))
    for seq in range(n):
        bars = [{"symbol": s, "o": str(bars_per_sym[s][seq]), "h": str(bars_per_sym[s][seq]),
                 "l": str(bars_per_sym[s][seq]), "c": str(bars_per_sym[s][seq]),
                 "o_depth": ["1000000000000"], "c_depth": ["1000000000000"]} for s in SYMS]
        lines.append(json.dumps({
            "type": "batch", "seq": seq, "t": seq * 3600000, "bars": bars, "fills": [],
            "account": {"cash_quote_units": "10000000000", "equity_quote_units": "10000000000",
                        "positions": []}}))
    lines.append(json.dumps({"type": "done", "seq": n, "account": {
        "cash_quote_units": "10000000000", "equity_quote_units": "10000000000", "positions": []}}))
    proc = subprocess.run([sys.executable, "main.py"], input="\n".join(lines),
                          capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0, proc.stderr
    return [json.loads(line) for line in proc.stdout.strip().splitlines()]


def test_cold_start_buys_every_symbol_at_7pct():
    replies = run_bot({s: [1000000] * 3 for s in SYMS})
    first = replies[0]["orders"]
    assert len(first) == 7 and all(o["side"] == "buy" for o in first)
    assert all(int(o["notional_quote_units"]) == 700000000 for o in first)


def test_no_orders_between_rebalances():
    replies = run_bot({s: [1000000] * 13 for s in SYMS})
    assert all(r["orders"] == [] for r in replies[1:12])


def test_flat_market_goes_to_cash_after_lookback():
    replies = run_bot({s: [1000000] * 14 for s in SYMS})
    # momentum is 0 everywhere, nothing confirms, no positions to sell
    assert replies[12]["orders"] == []


if __name__ == "__main__":
    test_cold_start_buys_every_symbol_at_7pct()
    test_no_orders_between_rebalances()
    test_flat_market_goes_to_cash_after_lookback()
    print("3 tests passed")
