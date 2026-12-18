# Strategy notes — Solana Hourly 72h Rotation

## The problem

72 hourly bars, 7 Solana symbols (FARTCOIN, JITOSOL, POPCAT, RAY, SOL, WETH,
WIF), $10,000 simulated USDC, long only, 25% max weight per symbol, 10 bps
fee + 5 bps slippage per side, orders decided on bar *t* fill at bar *t+1*
open. Guardrails: at least 8 trades, max drawdown ≤ 25%. A prize requires
net PnL above the house buy-and-hold baseline (equal weight, never trades).
The final window is recorded **after** entries close, so fitting the dev
window's exact path is worthless; the rule has to be causal and robust.

## What earlier editions taught

- A pure trend filter (cash when nothing confirms) beat buy-and-hold by
  hundreds of dollars on the dev downtrend but barely participated in a
  melt-up.
- A 5%-floor hybrid fixed participation but paid for the floor all the way
  down (−$520 dev full window) and diluted upside.
- Rebalancing every 6 bars churned: at 15 bps/side, 6-bar rotation was
  consistently worse than 12-bar rotation in every variant tested here
  (e.g. top-4/12-lookback: −$1,064 vs −$441 dev full).
- Cold-start exposure is the biggest single lever: equal-weight from bar 1
  eats the whole first-12h move; zero exposure fails the 8-trade guardrail
  in quiet windows (4 trades on dev last-72) and misses melt-ups.

## Chosen rule (main.py)

1. **Cold start** (<12 bars history): 7% in every symbol — 49% invested,
   half of buy-and-hold. Guarantees ≥14 trades (7 buys + flatten) even if
   nothing ever confirms.
2. **Confirm** every 12 bars: 12-bar momentum > 0 **and** EMA12 > EMA48.
3. **Rank** confirmed names by momentum / 24-bar volatility, with a 30%
   score bonus for names already held (sticky winners).
4. **Concentrate:** top 4 confirmed to 25% each (the cap); the rest to zero.
   Nothing confirmed → cash.
5. **Execution:** sells on the rebalance bar, buys topped up one bar later
   (sell proceeds never fund same-reply buys). 1%-of-equity minimum trade
   size keeps dust rebalances from paying fees.

Numeric bar set before building: dev last-72 at least $150 above
buy-and-hold, rolling-72 beat rate ≥6/9, mirrored last-72 > 0, trades ≥8,
drawdown ≤25%. All met (below) except the stretch stress target.

## Validation (walk-forward, no lookahead)

`python3 backtest.py <kit-dir>` — $10k, next-open fills, 15 bps/side,
flatten at end, cold starts (strategy sees only the window's own bars).
Mirrored = log returns negated (same volatility/correlation, uptrend proxy).

| Window | This bot | Buy-and-hold |
|---|---|---|
| Dev full 136 | −$200 | −$859 |
| Dev last 72 (cold) | −$51 | −$299 |
| Dev rolling 72 mean / beat | −$83 / 8 of 9 | −$280 |
| Mirrored full 136 | +$550 | +$911 |
| Mirrored last 72 (cold) | +$181 | +$262 |
| Mirrored rolling 72 mean / beat | +$106 / 2 of 9 | +$240 |
| Trades / max drawdown, dev last 72 | 17 / 0.9% | 14 / 5.4% |
| Stress-20 bootstrap 72h median (min/max) | −$124 (−$836 / +$642) | — |

## Known weaknesses (stated plainly)

- **Stress-20 median is negative (−$124)**, below the ≥0 stretch target in
  the design brief. The bootstrap pool is dominated by the dev downtrend;
  any long-only rule with real upside has a negative median there. A
  cash-heavier rule fixes the median and forfeits the top-10 upside this
  16k-entry field demands, so the trade was taken deliberately.
- **A from-bar-one melt-up still wins for buy-and-hold** (mirrored last-72:
  +$181 vs +$262). 49% cold exposure plus a 12-bar confirmation delay cannot
  match 100% invested from the first bar; the design closes most of the gap
  while keeping the downtrend margin (+$248 on dev last-72).
- **One regime of real evidence.** The mirrored window is a constructed
  proxy, not observed data; it preserves volatility and cross-correlation
  but not return asymmetry. EMA48 never matures inside 72 bars — it acts as
  a slow trend anchor seeded at the first close, which is what was tested.
- Parameters (7% cold, top-4 @ 25%, 12/12 lookback/rebalance, 30% sticky)
  sit in a flat region — neighbours move results by tens of dollars — but
  they were still selected with the dev window in view.
