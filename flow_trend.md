# Do BTC money flows call trend changes? (round 29 — flow signals as trend-turn indicators)

Run 2026-12-09 (Asia/Singapore). Script: [`scripts/flow_trend.py`](scripts/flow_trend.py).
Raw output: [`data/flow_trend_summary.txt`](data/flow_trend_summary.txt)
(per-event JSON: `data/flow_trend_events.json`, regenerated on each run).

```bash
python3 scripts/flow_trend.py      # from repo root; keyless, ~15 s; needs numpy and pandas
```

> Educational analysis only — not financial advice.

## Question

Den (Dec 9, 2026): do inflows/outflows of money into Bitcoin work as an indicator of a **change of
trend**, tested the same way as the earlier volume, Coinbase-premium and funding signals
(dzianisv/btc-dip-backtests rounds 1–28: first-crossing events, dedup, base-rate control,
holdout split, n always printed)?

Round 28 in btc-dip-backtests already tested ETF flows, exchange netflows and stablecoin supply as
**dip-entry** signals (conf28 = no new low in 28d and higher at +30d) — nothing cleared the bar.
This round asks a different question: do the flows **lead Weinstein stage changes**, and do they
shift 1/4/12-week forward returns away from the base rate?

## Method

- **Price:** Binance BTCUSDT spot daily klines (data-api.binance.vision), 2017-08-17..2026-12-08,
  resampled to Sat–Fri weeks (Friday UTC close). Incomplete current week dropped.
- **Trend changes (targets):** 30-week SMA of weekly closes; slope = MA30 vs 4 weeks earlier.
  Stage 2 week = close > MA30 and MA30 rising; Stage 4 = close < MA30 and MA30 falling.
  **Bull turn** = first Stage-2 week with no Stage-2 week in the prior 8; **bear turn** likewise for
  Stage 4. 2018-04..2026-12 gives **6 bull turns** (2019-05-24, 2020-05-15, 2021-08-13, 2023-02-03,
  2023-10-20, 2026-09-18) and **7 bear turns** (2018-06-22, 2019-12-27, 2021-09-24, 2021-12-17,
  2022-03-11, 2025-12-05, 2026-11-20). Only 1 bull and 2 bear turns fall in the ETF era.
- **Events:** first week a rule turns true; events within 4 weeks of a kept event dropped.
- **Look-ahead control:** every flow series is lagged 1 calendar day before it is sampled at the
  Friday close (ETF flows publish after the US close; CoinMetrics/DefiLlama dailies settle after
  the UTC day). So the "weekly" ETF sum is Fri→Thu sessions.
- **Metrics:** mean fwd return at 1/4/12 weeks; **right-way rate** (bull: up, bear: down) vs the
  unconditional base rate of every week in the same window; **permutation p** (mean 4w/12w fwd vs
  5,000 random same-size draws of weeks, one-sided); **turn precision** (same-direction stage turn
  within 8 weeks after the event) vs a random week; **recall** (share of turns with an event in the
  prior 8 weeks); **lead** (median weeks event→turn); **late** (event came after a same-direction
  turn already happened). **Holdout:** exchange/stablecoin in-sample < 2023-01-01, out-of-sample
  ≥ 2023 (same split as btc-dip-backtests); ETF 2024-01..2025-06 vs 2025-07..2026-12.
- **State tests:** every week (not events), fwd 4w/12w when the 4-week flow is positive vs negative.
- **Bar for an alert** (same spirit as btc-dip-backtests): right-way rate clearly above base with
  n ≥ 20, permutation p < 0.05 after accounting for the number of variants, and holding in both
  halves. **28 variants were tried** (25 event rules + 3 state tests), so ~1 false "p < 0.05" is
  expected by chance.

## Data

| Series | Source | Coverage | Notes |
|---|---|---|---|
| US spot BTC ETF net flow (daily) | Farside all-data table (`farside.co.uk/bitcoin-etf-flow-all-data/`) | 2024-01-11..2026-12-08, 746 sessions | Cross-checked vs TFTC tracker JSON (CC BY 4.0): 745 overlapping sessions, median diff $0.0M, max $8.9M, 0 days > $25M apart |
| Exchange in/out flows, exchange balance (BTC) | CoinMetrics community API `FlowInExNtv`, `FlowOutExNtv`, `SplyExNtv` | 2016-01..2026-12-08 | Netflow = in − out (+ = coins to exchanges). Recent days are "flash" (provisional) |
| Stablecoin supply | DefiLlama `stablecoincharts/all?stablecoin=1` (USDT) + `=2` (USDC) | 2017-11..2026-12-09 | Sum of circulating USD |
| Price | Binance BTCUSDT daily | 2017-08..2026-12-08 | |

Not used: CryptoQuant / Glassnode / CoinGlass (exchange-flow metrics are key-gated/paid); SoSoValue
not needed since Farside was reachable.

## Results

Base rates: ETF window (from 2024-01-19) 4w mean +1.8%, P(up 4w) 55%; exchange window (2017-03+) 4w
+4.2%, P(up) 53%; stablecoin window (2018-06+) 4w +3.6%, P(up) 54%.

### ETF flows (n tiny: 2 years, 1 bull + 2 bear turns)

| Signal | Dir | n | 4w mean | Right 4w (base) | Right 12w (base) | p4 / p12 | Turn prec (base) | IS / OOS right 4w |
|---|---|---|---|---|---|---|---|---|
| Weekly sum z < −1.5 (outflow shock) | bear | 9 | −7.5% | 56% (45%) | 62% (49%) | **0.02** / 0.19 | 12% (8%) | 0/3 · 5/6 |
| Same, read as contrarian buy | bull | 9 | −7.5% | 44% (55%) | 38% (51%) | 0.98 / 0.80 | 0% | — |
| Weekly sum z > +1.5 (inflow surge) | bull | 7 | +3.5% | 29% (55%) | 33% (51%) | 0.36 / 0.65 | 0% (6%) | 2/4 · 0/3 |
| 20-session sum flips − to + | bull | 9 | +5.2% | 67% (55%) | 62% (51%) | 0.23 / 0.30 | 12% (6%) | 3/4 · 3/5 |
| 20-session sum flips + to − | bear | 10 | −0.2% | 40% (45%) | 44% (49%) | 0.34 / 0.75 | 11% (8%) | 0/5 · 4/5 |
| First inflow week after ≥3 outflow weeks | bull | 7 | −0.1% | 71% (55%) | 71% (51%) | 0.63 / 0.46 | 0% | 3/3 · 2/4 |
| First outflow week after ≥3 inflow weeks | bear | 12 | +1.2% | 42% (45%) | 58% (49%) | 0.46 / 0.06 | 0% | 3/6 · 2/6 |
| Outflow streak reaches 4 weeks | bear | 5 | −2.8% | 50% (45%) | 25% (49%) | 0.27 / 0.72 | 25% (8%) | 1/1 · 1/3 |
| Outflow streak 4 weeks, contrarian buy | bull | 5 | −2.8% | 50% (55%) | 75% (51%) | 0.74 / 0.29 | 0% | — |
| Outflow streak reaches 6 weeks, contrarian buy | bull | 2 | +2.1% | 100% | 50% | n/a | 0% | 0 · 2/2 |
| Inflow streak reaches 4 weeks | bull | 9 | +2.4% | 56% (55%) | 56% (51%) | 0.42 / 0.43 | 0% | 3/6 · 2/3 |

State: 20-session ETF sum **negative** → fwd 12w +10.5%, up 66% (n=41 overlapping weeks) vs
**positive** → +1.1%, up 43% (n=95). Flows chase price; heavy outflow periods were followed by better,
not worse, 12-week returns in this 2-year sample — but overlapping windows and ~2 cycles make this
anecdote, not evidence.

### Exchange flows / balances (2017–2026)

| Signal | Dir | n | 4w mean | Right 4w (base) | Right 12w (base) | p4 / p12 | Turn prec (base) | IS / OOS right 4w |
|---|---|---|---|---|---|---|---|---|
| Weekly netflow z < −1.5 (big outflow) | bull | 27 | +3.4% | 48% (53%) | 54% (54%) | 0.56 / 0.69 | 15% (11%) | 53% (15) · 42% (12) |
| Weekly netflow z > +1.5 (big inflow) | bear | 21 | +9.2% | 40% (47%) | 50% (46%) | 0.85 / 0.84 | 0% (12%) | 29% (14) · 67% (6) |
| Balance 4w change flips to falling | bull | 38 | +4.4% | 50% (53%) | 58% (54%) | 0.47 / 0.29 | 13% (11%) | 29% (21) · 76% (17) |
| Balance 4w change flips to rising | bear | 38 | −0.8% | 55% (47%) | 50% (46%) | 0.06 / 0.80 | 14% (12%) | 48% (21) · 65% (17) |
| Balance 13w change z < −1.5 | bull | 9 | +8.7% | 67% (53%) | 78% (54%) | 0.24 / 0.23 | 22% (11%) | 57% (7) · 2/2 |
| Balance 13w change z > +1.5 | bear | 5 | +7.8% | 40% (47%) | 0% (46%) | 0.67 / 0.74 | 0% | — |
| Net outflow streak reaches 4 weeks | bull | 18 | +3.6% | 59% (53%) | 50% (54%) | 0.54 / 0.71 | 12% (11%) | 43% (7) · 70% (10) |
| Net inflow streak reaches 4 weeks | bear | 18 | +0.4% | 50% (47%) | 56% (46%) | 0.23 / **0.03** | 11% (12%) | 62% (13) · 20% (5) |

State: 4-week netflow into exchanges → fwd 4w +5.3% (up 52%, n=253) vs out of exchanges +3.1%
(up 54%, n=229). No separation.

### Stablecoin supply (USDT + USDC, 2018–2026)

| Signal | Dir | n | 4w mean | Right 4w (base) | Right 12w (base) | p4 / p12 | Turn prec (base) | IS / OOS right 4w |
|---|---|---|---|---|---|---|---|---|
| **4w growth flips to + (from ≤ 0)** | bull | 13 | +6.6% | **77% (54%)** | 62% (56%) | 0.28 / 0.44 | **31% (12%)** | 3/4 · 7/9 |
| 4w growth flips to − | bear | 14 | +0.5% | 50% (46%) | 54% (44%) | 0.27 / 0.22 | 15% (12%) | 4/5 · 3/9 |
| 4w growth z > +1.5 | bull | 7 | +10.9% | 71% (54%) | 57% (56%) | 0.15 / 0.45 | 14% (12%) | 2/2 · 3/5 |
| 4w growth z < −1.5 | bear | 8 | +1.5% | 38% (46%) | 57% (44%) | 0.39 / 0.28 | 14% (12%) | 1/3 · 2/5 |
| 13w growth flips + | bull | 5 | −1.0% | 60% (54%) | 50% (56%) | 0.70 / 0.82 | 0% | 0/1 · 3/4 |
| 13w growth flips − | bear | 6 | −4.3% | 67% (46%) | 60% (44%) | 0.15 / 0.23 | 20% (12%) | 2/2 · 2/4 |

State (largest sample, the most useful finding): 4-week USDT+USDC growth **negative** → fwd 4w
**−1.8%**, up 46% (n=112) vs **positive** → **+5.8%**, up 57% (n=323). 12w: +9.3% vs +15.6%.
This is a regime/liquidity filter, not a turn caller.

## Verdict

- **No flow signal clears the bar as a trend-turn caller.** Turn precision is 0–31% against
  6–12% base rates on n = 2–38, and recall is mostly driven by noisy rules that fire 38 times.
- The two p < 0.05 cells are what 28 variants produce by chance: ETF outflow-shock bear
  (p4 = 0.02, n=9, 0/3 in the first half, 5/6 in the second) and exchange inflow-streak bear
  (p12 = 0.03, n=18, OOS 1/5).
- **Best candidate: stablecoin 4-week supply growth turning positive** — 77% right at 4w vs 54%
  base, turn precision 31% vs 12%, holds in both halves (3/4, 7/9), but n=13 and the mean-return
  permutation p is only 0.28. Same conclusion as btc-dip-backtests round 28 (stablecoin +2%/30d
  61.5%, n=13): candidate, not a signal.
- **ETF flows follow price.** Inflow surges came near local highs (29% right), outflow streaks near
  local lows; the 6-week outflow streak has only 2 precedents (2025-11-21, 2026-06-19).
- **Exchange netflows have no edge** in either direction since 2017 (right-way within ±7 pp of base,
  all p > 0.2 except chance cells).

## Current reading (week ending Fri 2026-12-04, data through 2026-12-08)

- BTC weekly close $45,500, MA30 $70,533 (−35.5%), MA30 falling → **Stage 4** (bear turn 2026-11-20).
  Latest daily close $47,328 (Dec 8).
- ETF: 6 straight calendar weeks of net outflows through Dec 4 (−$1.28B, −$1.07B, −$1.79B, −$1.64B,
  −$1.80B for the last five); weekly z −1.73; 20-session sum −$6.17B. Dec 7 +$214M, Dec 8 −$15.9M.
  Precedent for a 6-week streak: n=2, not usable.
- Exchanges: +41,300 BTC net into exchanges last week (z +3.15), balance 2.75M BTC (+1.6% over 4w).
  Classic "bearish" read, but this rule had no edge (40% right, n=21).
- Stablecoins: USDT+USDC $241.6B, 4w −2.9%, 13w −6.1% → **contracting liquidity regime**
  (historically fwd 4w −1.8%, up 46%). A flip back to positive 4w growth is the one flow event
  worth watching.

## Alert recommendation

Not worth a standalone flow alert. If anything, add one **context line** to the existing Monday
review (~9 AM ET): USDT+USDC 4-week growth sign, flagged when it flips back to positive — marked
"candidate, n=13, forward test". Keep ETF weekly flows as narrative context only.

## Data gaps and caveats

- ETF sample is ~2 years / ~2 cycles with 1 bull and 2 bear stage turns; no meaningful OOS split.
- CryptoQuant, Glassnode, CoinGlass exchange-flow series not used (paid / key-gated). CoinMetrics
  community covers a curated exchange set; latest days are provisional "flash" values.
- Stage turns are few (13 total since 2018), so precision/recall percentages move a lot with one event.
- Overlapping 4w/12w windows in the state tests inflate the apparent n.
