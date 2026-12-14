# Round 19 addendum — first-in-cluster another-low rate (2026-12-14)

Addendum to `uptrend-backtest-crypto-r19-2026-12-07.md` (§1 and §5).
The pooled another-low rates in the original report are superseded by
the first-in-cluster rates below. The original r19 report is kept as a
historical record; its §1/§5 pooled cells (53.3% / 60.9%) must not be
quoted in alerts or in the article.

Script: `scripts/knife_conditions.py` §8 `first_in_cluster`
(dzianisv/btc-dip-backtests, commit `f9ae079`). Rerun Dec 14, 2026
reproduces every figure below exactly. Data: Binance BTCUSDT daily
2017–2026, Bitstamp BTC/USD daily 2014–2026, through 2026-12-14.
The current Dec 4, 2026 week has no 28-day forward data yet and is
excluded from every cell.

## Why the pooled rate was wrong

Pooled counting treats every first-knife week as an independent case.
It is not: cases whose Friday closes are <56 days apart have
overlapping days 8–28 outcome windows and belong to the same fall.
E.g. the 2018 bear market contributed 13 first-knife weeks in one
gate episode. First-in-cluster counting keeps only the first case
per cluster (Friday closes >56 days apart, chained), so one fall
counts once.

## Results — another low below the early low, days 8–28

Event: intraday low in days 8–28 after the knife-week Friday close
falls below the early low (min of the knife-week low and days 1–7
lows). Conditional on the early low having printed in days 1–7 and
the fall surviving to day 8 (survival-conditional, not the
unconditional rate from the knife close).

| Cell | Binance | Bitstamp |
|---|---|---|
| Early low printed, days 8–28 | **47.1% (8/17)**, Wilson 95% 26.2–69.0% | 56.0% (14/25), Wilson 95% 37.1–73.3% |
| Depth < −45% + early low, days 8–28 | **37.5% (3/8)**, Wilson 95% 13.7–69.4% | 36.4% (4/11), Wilson 95% 15.2–64.6% |
| Early low printed, days 8–56 (Binance only) | 52.9% (9/17), Wilson 95% 31.0–73.8% | — |

Median undershoot when another low happens: Binance −13.4% (n=8)
overall, −7.9% (n=3) deep; Bitstamp −13.4% (n=14) overall,
−18.1% (n=4) deep — a real further leg down, not a marginal
undercut. Median +30d after the knife close: Binance +7.4% overall,
+15.4% deep.

## What to quote

Another low below an already-printed early low is roughly a coin
flip: **37–47% on Binance (37.5% deep, 47.1% overall)**, with wide
Wilson intervals (n=8 and n=17). Never 53.3% / 60.9% (pooled,
double-counted) and never 87% (that is the unconditional new-low
rate before the early low prints).

## Limits

- Small n: 17 clusters Binance, 8 in the deep cell. The deep-cell
  Wilson interval spans 14–69%.
- No holdout split was run for §8 (pre-2023 vs 2023+): the Dec 13
  audit found deep pre-2023 52.6% (10/19 pooled) vs 2023+ 4/4
  (pooled) — too thin to claim stability.
- The rate is survival-conditional: as days 8–28 elapse without a
  new low, the remaining-window probability falls; do not quote the
  day-8 rate days later without recomputing it.
