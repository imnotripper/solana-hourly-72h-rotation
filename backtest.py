"""Walk-forward check of the main.py rule on the kit dev window.

Usage: python3 backtest.py <kit-dir>
Simulates $10,000, next-open fills, 15 bps/side (10 fee + 5 slippage),
25% cap, flatten at the end. Cold starts: the strategy only sees bars from
each window's first bar, exactly as in the 72h final window. Also reports a
mirrored-return proxy (log returns negated: same vol/correlation, uptrend)
and a 20-path block-bootstrap stress median (12h blocks resampled jointly
across symbols from dev+mirror, seed fixed)."""
import gzip
import json
import math
import random
import statistics
import sys
from pathlib import Path

COST = 0.0015
CAPITAL = 10000.0


def load(kit, mirror=False):
    syms, opens, closes = [], {}, {}
    for path in sorted((Path(kit) / "dataset" / "bars").glob("*.ndjson.gz")):
        sym = path.name.split(".")[0]
        rows = [json.loads(line) for line in gzip.open(path, "rt")]
        base = int(rows[0]["o"])
        o = [int(r["o"]) / base for r in rows]
        c = [int(r["c"]) / base for r in rows]
        if mirror:
            mc = [1.0]
            for i in range(1, len(c)):
                mc.append(mc[-1] * math.exp(-math.log(c[i] / c[i - 1])))
            c, o = mc, [1.0] + mc[:-1]
        syms.append(sym)
        opens[sym], closes[sym] = o, c
    return syms, opens, closes


class Market:
    def __init__(self, syms, opens, closes):
        self.syms, self.o, self.c = syms, opens, closes
        self.n = len(closes[syms[0]])

    def ema(self, sym, t, span, h0):
        k = 2 / (span + 1)
        out = self.c[sym][h0]
        for i in range(h0 + 1, t + 1):
            out = self.c[sym][i] * k + out * (1 - k)
        return out

    def sim(self, rule, start, end):
        cash, units, trades, pending = CAPITAL, {s: 0.0 for s in self.syms}, 0, None
        peak, drawdown = CAPITAL, 0.0
        for t in range(start, end):
            if pending is not None:
                equity = cash + sum(units[s] * self.o[s][t] for s in self.syms)
                for s in self.syms:
                    cur, want = units[s] * self.o[s][t], pending.get(s, 0) * equity
                    if cur - want > max(10, 0.01 * equity):
                        cash += (cur - want) * (1 - COST)
                        units[s] -= (cur - want) / self.o[s][t]
                        trades += 1
                for s in self.syms:
                    cur, want = units[s] * self.o[s][t], pending.get(s, 0) * equity
                    if want - cur > max(10, 0.01 * equity) and cash > 10:
                        buy = min(want - cur, cash / (1 + COST))
                        cash -= buy * (1 + COST)
                        units[s] += buy / self.o[s][t]
                        trades += 1
                pending = None
            equity = cash + sum(units[s] * self.c[s][t] for s in self.syms)
            peak = max(peak, equity)
            drawdown = max(drawdown, 1 - equity / peak)
            if t < end - 1:
                weights = {s: units[s] * self.c[s][t] / equity for s in self.syms}
                pending = rule(self, t, weights, t - start, start)
        held = sum(units[s] * self.c[s][end - 1] for s in self.syms)
        return cash + held * (1 - COST) - CAPITAL, trades + sum(1 for s in self.syms if units[s] > 0), drawdown


def buy_hold(m, t, w, age, h0):
    return {s: 1 / 7 for s in m.syms} if age == 0 else w


def rotation():
    held = set()

    def rule(m, t, w, age, h0):
        nonlocal held
        if age % 12 != 0:
            return w
        if age < 12:
            return {s: 0.07 for s in m.syms}
        ranked = []
        for s in m.syms:
            mom = m.c[s][t] / m.c[s][t - 12] - 1
            if mom <= 0 or not m.ema(s, t, 12, h0) > m.ema(s, t, 48, h0):
                continue
            rets = [math.log(m.c[s][i] / m.c[s][i - 1]) for i in range(max(h0 + 1, t - 23), t + 1)]
            vol = max(statistics.pstdev(rets), 1e-4) if len(rets) > 1 else 0.01
            score = mom / vol * (1.30 if s in held else 1.0)
            ranked.append((score, s))
        ranked.sort(reverse=True)
        picks = [s for _, s in ranked[:4]]
        held = set(picks)
        return {s: (0.25 if s in picks else 0.0) for s in m.syms}

    return rule


def stress20(dev, mir):
    """20 bootstrap 72h paths: 12h blocks of joint log returns, dev+mirror pooled."""
    rng = random.Random(20261218)
    pools = []
    for market in (dev, mir):
        for start in range(0, market.n - 12, 6):
            pools.append((market, start))
    results = []
    for _ in range(20):
        closes = {s: [1.0] for s in dev.syms}
        while len(closes[dev.syms[0]]) < 73:
            market, start = pools[rng.randrange(len(pools))]
            for i in range(start + 1, start + 13):
                for s in dev.syms:
                    closes[s].append(closes[s][-1] * market.c[s][i] / market.c[s][i - 1])
        closes = {s: v[:73] for s, v in closes.items()}
        opens = {s: [1.0] + closes[s][:-1] for s in dev.syms}
        results.append(Market(dev.syms, opens, closes).sim(rotation(), 0, 72)[0])
    return statistics.median(results), min(results), max(results)


def main():
    kit = sys.argv[1] if len(sys.argv) > 1 else "."
    dev = Market(*load(kit))
    mir = Market(*load(kit, mirror=True))
    for label, market in (("dev", dev), ("mirrored", mir)):
        full = market.sim(rotation(), 0, market.n)[0]
        last72, trades, dd = market.sim(rotation(), market.n - 72, market.n)
        bh72 = market.sim(buy_hold, market.n - 72, market.n)[0]
        rolls = [market.sim(rotation(), s, s + 72)[0] for s in range(0, market.n - 71, 8)]
        bh_rolls = [market.sim(buy_hold, s, s + 72)[0] for s in range(0, market.n - 71, 8)]
        beat = sum(1 for a, b in zip(rolls, bh_rolls) if a > b)
        print(f"{label}: full136 {full:+.0f}  last72 {last72:+.0f} (buy-hold {bh72:+.0f})  "
              f"rolling72 mean {statistics.mean(rolls):+.0f} beat {beat}/{len(rolls)}  "
              f"trades72 {trades} maxDD72 {dd:.1%}")
    median, lo, hi = stress20(dev, mir)
    print(f"stress-20 bootstrap 72h: median {median:+.0f}  min {lo:+.0f}  max {hi:+.0f}")


if __name__ == "__main__":
    main()
