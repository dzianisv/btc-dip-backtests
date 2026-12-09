# Is a touch of CVDD a buy signal? (round 30 — Willy Woo's Cumulative Value-Days Destroyed)

Run 2026-12-09. Script: [`scripts/cvdd_bottom.py`](scripts/cvdd_bottom.py).
Raw output: [`data/cvdd_summary.txt`](data/cvdd_summary.txt)
(per-event JSON: `data/cvdd_events.json`, regenerated on each run).

```bash
python3 scripts/cvdd_bottom.py | tee data/cvdd_summary.txt   # from repo root; keyless, ~10 s; needs numpy and pandas
```

> Educational analysis only — not financial advice.

## Question

Den (Dec 9, 2026): the "bitcoin bottom signal" line on the Glassnode-style chart is CVDD. Price
came down to it in 2015, late 2018, late 2022 and now. Can it be used as a **buy** signal, tested the
same way as the volume, Coinbase-premium and weekly-close signals (rounds 1–29)?

CVDD = Σ(coin-days destroyed × price) / (market age in days × 6,000,000). It only ever rises.
The 6,000,000 is Woo's own calibration, picked in 2019 so the line sat near the earlier lows —
so the fit to 2011–2018 is partly built in; 2022 is the only bottom that came after publication.

## Data

- **CVDD and USD daily close:** [Bitview](https://bitview.space) series `cvdd` and `price_close`, index
  `day1` (CC BY 4.0, computed from every block's coin days destroyed since genesis; Bitview documents the
  formula above). CVDD starts 2010-12-07; the test sample starts 2013-01-01 (CVDD needs ~1.5 years
  after the first price to settle).
- **Date alignment checked:** Bitview `day1` index *i* = 2009-01-01 + *i*. Daily-return correlation with
  Binance BTCUSDT is 0.945 at that alignment and |r| < 0.05 at every other shift (−2…+2 days).
  Median |Bitview/Binance − 1| on the close = 0.25% (3,401 days).
- **Sources that did not work for full history:** BGeometrics / bitcoin-data.com has a CVDD endpoint but
  the free tier is capped to the last 4 years (`HISTORY_LIMIT_EXCEEDED` before Dec 2022) and its CVDD is
  on a different scale (0.29× Woo's at the end; log-change correlation 0.99 with Bitview over the
  overlap — same shape, different constant). Bitbo's CVDD API returns 401 without a key, ChartInspect has no
  public API that I could find, Glassnode CVDD needs a key, and CoinMetrics community has no coin-days-destroyed
  metric, so CVDD could not be rebuilt from it. BGeometrics is used only as a shape cross-check.
- **Verified against Den's chart (price touches CVDD in 2015, late 2018, late 2022, now).** Lowest daily
  close ÷ CVDD around each low: 2015-01-14 **1.14**, 2018-12-14 **1.10**, 2022-11-21 **1.04**; 2011-11-18
  1.42. So the first three were *approaches within 4–14%*, not closes below CVDD. The first close **at or
  below** CVDD in the whole history is **2026-12-04**; the low so far is 0.866 on 2026-12-05
  ($42.8k vs CVDD $49.4k). That matches the chart (price on the line now) and the 2015/2018/2022 clusters,
  with the caveat that the earlier "touches" were near-touches.

## Method (pre-registered, same as rounds 1–29)

- Weekly bars, **Sunday UTC close**; incomplete final week dropped.
- **Event** = first week a rule turns true; any event within 4 weeks of a kept event is dropped.
- **Forward returns** at 4, 8, 12, 26, 52 weeks. **Hit** = up. Median return. **Worst drawdown** = lowest
  daily close in the next *h* weeks vs the entry close.
- **Base rate** = share of *all* weeks in the same window (rule's validity start → last week with a full
  *h*-week window) that were up. **p** = exact one-sided binomial vs that base rate. Events are >4 weeks
  apart but their *h*-week windows still overlap, so p is optimistic.
- **Holdout:** events before 2023-01-01 vs 2023-01-01 on (same split as every earlier round).
- **Bar:** hit ≥ 75% with n ≥ 20 and the out-of-sample half also ≥ 75%.
- **Variants:** 8 event rules (below) × 5 horizons = 30 scored cells. Nothing else was run; the
  Sunday-close and 2013 start were fixed before looking.

| Rule | Definition |
|---|---|
| T0 | close ≤ CVDD (touch) |
| Z10 / Z20 / Z30 | close ≤ 1.10 / 1.20 / 1.30 × CVDD (zone entry) |
| P05 / P10 | price/CVDD ≤ its expanding 5th / 10th percentile of *prior* weeks (needs 104 weeks) |
| Z10W / Z30W | Z10 / Z30 and weekly close > 10-week MA (Weinstein timing confirm) |

## Results

Hit rate = % of events up at +h weeks (k/n) **vs base rate of all weeks**. Median and p are at 12w / 52w.
Worst DD = worst drawdown before the bar over 12w/52w windows. Pre/post = <2023 / ≥2023.

| Rule | Events | 4w | 12w | 26w | 52w | Median 12w / 52w | Worst DD | p 12w / 52w | Pre / post 12w | Pre / post 52w |
|---|---|---|---|---|---|---|---|---|---|---|
| T0 touch | 1 (2026-12-06, no forward data yet) | – | – | – | – | – | – | – | – | – |
| Z10 | 3 | 100% (2/2) vs 56% | 100% (2/2) vs 57% | 100% (2/2) vs 63% | 100% (2/2) vs 69% | +54% / +141% | −4% | 0.33 / 0.47 | 100% (1/1) / 100% (1/1)¹ | 100% (1/1) / 100% (1/1)¹ |
| Z20 | 3 | 100% (2/2) vs 56% | 100% (2/2) vs 57% | 100% (2/2) vs 63% | 100% (2/2) vs 69% | +31% / +123% | −4% | 0.33 / 0.47 | 100% (2/2) / – | 100% (2/2) / – |
| Z30 | 6 | 100% (5/5) vs 56% | 80% (4/5) vs 57% | 100% (4/4) vs 63% | 100% (4/4) vs 69% | +37% / +118% | −16% | 0.29 / 0.22 | 75% (3/4) / 100% (1/1) | 100% (4/4) / – |
| P05 | 12 | 55% (6/11) vs 56% | 55% (6/11) vs 57% | 50% (5/10) vs 63% | 89% (8/9) vs 69% | +6% / +54% | −53% | 0.70 / 0.17 | 44% (4/9) / 100% (2/2) | 89% (8/9) / – |
| P10 | 11 | 60% (6/10) vs 56% | 60% (6/10) vs 57% | 60% (6/10) vs 63% | 86% (6/7) vs 69% | +13% / +75% | −56% | 0.57 / 0.30 | 50% (3/6) / 75% (3/4) | 83% (5/6) / 100% (1/1) |
| Z10W | 0 | – | – | – | – | – | – | – | – | – |
| Z30W | 1 (2019-02-10) | 100% (1/1) | 100% (1/1) | 100% (1/1) | 100% (1/1) | +57% / +177% | −2% | 0.57 / 0.69 | 100% (1/1) / – | 100% (1/1) / – |

¹ Z10's three events are 2022-11-13, 2023-01-01 and the open 2026-12-06. The 2023-01-01 "out-of-sample" event is the
*same cycle bottom* as 2022-11-13 (7 weeks later), so the pre/post split does not give two independent cycles.

Per-event dates, entry price, CVDD, ratio and every horizon's return are in the script output and
`data/cvdd_events.json`. The cycle-bottom events: **2018-12-16** (Z20; $3,235, ratio 1.11: +9% / +21% / +179% /
+119% at 4/12/26/52w), **2022-11-13** (Z10/Z20; $16,381, ratio 1.09: +4% / +40% / +64% / +127%),
**2019-02-10** (Z30W; ratio 1.23: +7% / +57% / +215% / +177%).

Weeks in state (clustered, **not** independent): Z20 was true for 15 weeks, Z30 for 25 weeks; the 4-week
hit rate across all those weeks is 86–91%, and 100% at 26/52 weeks. That is the same three cycle bottoms
counted many times, not more evidence.

## Verdict

**Nothing clears Den's bar (75% with n ≥ 20, holding out of sample). No rule reaches n = 20 — the largest
is n = 11 at any horizon.** There have been only three previous bottoms (2015, 2018, 2022) in the
sample, so the sample cannot reach n = 20 by construction.

- **The tight rules hit 100% but on 2–6 events**, and every p-value is far from significant (best 0.054 for
  Z30 at 4 weeks, n=5; nothing near the Bonferroni threshold 0.0017 for 30 cells). A 100% hit rate on 2
  events beats a 57–69% base rate by chance about a third of the time.
- **The percentile rules (P05/P10)** have n = 11–12 but no edge at 4–26 weeks (50–60% vs 56–63% base,
  with worst drawdowns of −53% to −56% before the bar); they only look good at 52 weeks (86–89% vs 69% base,
  p 0.17–0.30), which is mostly "bitcoin is up a year after most dates".
- **What the data does say:** every previous approach to within ~10–20% of CVDD came near the cycle low
  and was followed by a gain at 12/26/52 weeks, with a worst drawdown of only −4% (Z10/Z20) before the bar.
  That is a consistent *pattern*, not a *tested edge*, and it was calibrated onto those lows.
- **Multiple testing:** 8 rules × 5 horizons = 30 cells → expect ~1.5 cells with p < 0.05 by chance; found 0.
  The rules are nested (T0 ⊂ Z10 ⊂ Z20 ⊂ Z30; P05 ⊂ P10), so they are not independent tests either.
- **Sunday-close sensitivity:** the daily closes reached 1.14 (2015-01-14, a Wednesday) and 1.10 (2018-12-14, a Friday),
  so Z10 misses 2015 and 2018 on Sunday closes (2018 fires at Z20 on the 12-16 Sunday close, ratio 1.11). Not tuned further —
  that would be another variant.

## Current state (as of 2026-12-09)

- Latest full UTC day **2026-12-08**: BTC **$47,375**, CVDD **$50,427**, price/CVDD **0.939** (−6.1% below CVDD).
- Last weekly Sunday close **2026-12-06**: BTC $46,229, CVDD $50,288, ratio **0.919**; 10-week MA $71,601, so the
  weekly close is **below** its 10-week MA (Weinstein confirm not met).
- **Firing now:** T0 (touch), Z10, Z20 — all three fired as new events at the 2026-12-06 close; Z30, P05, P10 are
  also true (their events were 2026-11-22 and 2026-11-15). **Not firing:** Z10W, Z30W (close under the 10-week MA).
- The expanding percentile thresholds are 1.37 (5th) and 1.48 (10th), so both are far above the current ratio.
- **No precedent:** the lowest daily ratio ever before this episode was 1.044 (2022-11-21); the current
  episode went to 0.866 on 2026-12-05. A close *below* CVDD has never happened before in this series, so the
  "buy at the touch" cases have n = 0 and their forward returns are unknown (the T0 event has no data yet).

## Caveats

- Three real bottoms (2015, 2018, 2022) plus the current open one. That is a pattern, not a sample.
- The 6,000,000 constant was fitted to old lows; CVDD's scale is a convention (BGeometrics uses a different one),
  so "touch" and the 1.10/1.20/1.30 zones depend on that constant. Bitview's CVDD agrees with Cryptokeyhole's published year-end figures to ~1%
  (≈$15.17k vs $15.21k at the end of 2022).
- ETF custody and exchange reorganisations move old coins without a change of ownership and can inflate coin days
  destroyed in this cycle; CVDD ignores that, and only rises.
- Weekly Sunday close: touch-and-bounce inside a week is invisible. Daily bars would give more events but were not
  pre-registered.
- Bitview's price is a daily UTC close that differs from Binance by about 0.25% (median), irrelevant at these horizons.
