"""Solana hourly 72h rotation bot — agent-fun/bars-replay/v1, stdlib only.

Design (see STRATEGY.md for the measured evidence):
- Cold start: 7% in every symbol (49% invested) while fewer than 12 bars of
  history exist. Half of buy-and-hold's exposure, so a melt-up is participated
  in and a liquidation is only half eaten; it also guarantees trade count.
- Every 12 bars: rank symbols that confirm (12-bar momentum > 0 and
  EMA12 > EMA48) by momentum / 24-bar volatility, with a 30% score bonus for
  names already held (sticky winners, less churn at 15 bps/side).
- Top 4 confirmed names go to 25% each (the per-symbol cap); everything else
  goes to zero. No confirmed name means cash — the filter, not a floor, is
  what beats buy-and-hold in a downtrend.
- Sells are issued on the rebalance bar; buys are topped up one bar later,
  because a sell's proceeds never fund a buy in the same reply.
- Orders decided on bar t fill at bar t+1's open (harness latency), so every
  signal here uses closes up to and including bar t only. No lookahead.
"""
import json
import math
import statistics
import sys

COLD_WEIGHT = 0.07
TARGET_WEIGHT = 0.25
TOP_K = 4
LOOKBACK = 12
REBALANCE_EVERY = 12
STICKY_BONUS = 0.30
MAX_SLIPPAGE_BPS = 500
MIN_TRADE_FRACTION = 0.01


class Bot:
    def __init__(self, hello):
        self.hello = hello
        self.symbols = [s["symbol"] for s in hello["symbols"]]
        self.meta = {s["symbol"]: s for s in hello["symbols"]}
        self.quote_scale = int(hello["capital"]["quote_scale"])
        self.warmup = int(hello.get("warmup_bars", 0))
        self.closes = {s: [] for s in self.symbols}
        self.latest = {}
        self.cash = int(hello["capital"]["quote_units"])
        self.equity = self.cash
        self.positions = {}
        self.seq = -1
        self.tradable = 0
        self.pending_targets = None
        self.held_picks = set()
        self.order_no = 0

    def value(self, symbol, qty):
        bar = self.latest.get(symbol)
        if bar is None or qty == 0:
            return 0
        meta = self.meta[symbol]
        scale = 10 ** (int(meta["qty_scale"]) + int(meta["price_scale"]))
        return qty * int(bar["c"]) * 10 ** self.quote_scale // scale

    def ema(self, symbol, span):
        series = self.closes[symbol]
        k = 2.0 / (span + 1)
        out = series[0]
        for price in series[1:]:
            out = price * k + out * (1 - k)
        return out

    def momentum(self, symbol, span):
        series = self.closes[symbol]
        if len(series) <= span:
            return None
        return series[-1] / series[-1 - span] - 1.0

    def volatility(self, symbol, span=24):
        series = self.closes[symbol][-(span + 1):]
        returns = [math.log(series[i] / series[i - 1]) for i in range(1, len(series))]
        if len(returns) < 2:
            return 0.01
        return max(statistics.pstdev(returns), 1e-4)

    def target_weights(self):
        if self.tradable <= LOOKBACK:
            return {s: COLD_WEIGHT for s in self.symbols}
        ranked = []
        for symbol in self.symbols:
            mom = self.momentum(symbol, LOOKBACK)
            if mom is None or mom <= 0:
                continue
            if not self.ema(symbol, 12) > self.ema(symbol, 48):
                continue
            score = mom / self.volatility(symbol)
            if symbol in self.held_picks:
                score *= 1.0 + STICKY_BONUS
            ranked.append((score, symbol))
        ranked.sort(reverse=True)
        picks = [symbol for _, symbol in ranked[:TOP_K]]
        self.held_picks = set(picks)
        return {s: (TARGET_WEIGHT if s in picks else 0.0) for s in self.symbols}

    def orders_for(self, targets, sells_only):
        if self.equity <= 0:
            return []
        orders = []
        min_notional = max(10 ** self.quote_scale, int(self.equity * MIN_TRADE_FRACTION))
        for symbol in self.symbols:
            held = self.positions.get(symbol, 0)
            current = self.value(symbol, held)
            want = int(targets.get(symbol, 0.0) * self.equity)
            if current - want > min_notional and held > 0:
                sell_value = current - want
                qty = held if want == 0 else held * sell_value // current
                if qty > 0:
                    orders.append(self.order("sell", symbol, qty))
            elif not sells_only and want - current > min_notional:
                spend = min(want - current, self.cash)
                if spend > min_notional:
                    orders.append(self.order("buy", symbol, spend))
        return orders

    def order(self, side, symbol, amount):
        self.order_no += 1
        key = "notional_quote_units" if side == "buy" else "qty"
        return {"side": side, "client_id": f"o{self.order_no}", "symbol": symbol,
                key: str(amount), "max_slippage_bps": MAX_SLIPPAGE_BPS}

    def on_batch(self, batch):
        self.seq = int(batch["seq"])
        for bar in batch["bars"]:
            symbol = bar["symbol"]
            if symbol in self.closes:
                self.closes[symbol].append(int(bar["c"]))
                self.latest[symbol] = bar
        account = batch["account"]
        self.cash = int(account["cash_quote_units"])
        self.equity = int(account["equity_quote_units"])
        self.positions = {p["symbol"]: int(p["qty"]) for p in account["positions"]}
        if self.seq < self.warmup:
            return []
        self.tradable += 1
        if self.pending_targets is not None:
            targets, self.pending_targets = self.pending_targets, None
            return self.orders_for(targets, sells_only=False)
        if (self.tradable - 1) % REBALANCE_EVERY == 0:
            targets = self.target_weights()
            sells = self.orders_for(targets, sells_only=True)
            if sells:
                self.pending_targets = targets
                return sells
            return self.orders_for(targets, sells_only=False)
        return []


def main():
    bot = None
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        msg = json.loads(line)
        kind = msg.get("type")
        if kind == "hello":
            bot = Bot(msg)
        elif kind == "batch" and bot is not None:
            reply = {"type": "reply", "seq": msg["seq"], "orders": bot.on_batch(msg)}
            sys.stdout.write(json.dumps(reply, separators=(",", ":")) + "\n")
            sys.stdout.flush()
        elif kind == "done":
            return


if __name__ == "__main__":
    main()
