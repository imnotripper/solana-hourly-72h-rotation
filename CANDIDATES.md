# Candidate log (dev window, cold-start walk-forward)

All figures: $10k, next-open fills, 15 bps/side, flatten at end.
Dev = kit window (downtrend, buy-and-hold −$859 full / −$299 last-72).
Mirrored = negated log returns (uptrend proxy, buy-and-hold +$911 / +$262).

| Candidate | Dev 136 | Dev 72 | Roll mean/beat | Mir 136 | Mir 72 |
|---|---|---|---|---|---|
| Buy-and-hold | −859 | −299 | −280 / — | +911 | +262 |
| 5% floor hybrid (prior edition) | −520 | −161 | −190 / 7-9 | +1016 | +187 |
| Dip-buy losers | −1057 | −96 | −249 / 4-9 | +1077 | +187 |
| Rotation top2 L12 R12 | −460 | −87 | −180 / 5-9 | +426 | +192 |
| Rotation top3 L12 R12 | −417 | −87 | −156 / 6-9 | +418 | +180 |
| Rotation top4 L12 R6 (churn) | −1064 | −147 | −331 / 4-9 | −101 | +71 |
| Rotation top4 L24 R12 | −1278 | −228 | −293 / 5-9 | +665 | +252 |
| Rotation top4 L12 R12, equal cold | −441 | −87 | −148 / 7-9 | +574 | +219 |
| Rotation top4 L12 R12, zero cold | −172 | −17 | −20 / 8-9 | +285 | +179 |
| **Chosen: 7% cold, EMA12/48, sticky 30%** | **−200** | **−51** | **−83 / 8-9** | **+550** | **+181** |

Zero-cold looks best on dev but made only 4 trades on dev last-72 — below
the 8-trade guardrail — and gives up melt-up participation. The 7% cold
start is the cheapest insurance that keeps both guardrail and upside.
12-bar rebalancing beat 6-bar in every pairing; 24-bar lookback lagged the
turn; dip-buying won the mirror and lost the dev window outright.
