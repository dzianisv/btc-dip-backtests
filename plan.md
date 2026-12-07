# Plan: round 28 — new BTC entry-signal ideas

Created and run 2026-12-07. Script: [`scripts/new_ideas.py`](scripts/new_ideas.py).
Reproduce with:

```bash
python3 scripts/new_ideas.py
```

## Question

After 27 rounds, the only reliable fall signal is the weekly knife
(close in the bottom third of the week's range inside a fall → new low
within 28 days, 87.4%), and no early turn signal clears the bar.
This round tests the remaining ideas that had never been tested with
quotable numbers: Coinbase volume share, open-interest reset, long
liquidations flush, options skew and DVOL fade, stablecoin supply
growth, ETF flows, exchange netflows.

## Method (same for every hypothesis)

- **Context (knife gate):** only days inside a fall count — close at
  least 10% below the trailing 364-day maximum close, OR close below
  a falling 210-day moving average. Trailing data only, no lookahead.
- **Events:** first day the rule becomes true (first crossing), then
  deduplicated: events within 28 days of a kept event are dropped.
  Hourly rules are scored at that day's daily close.
- **Entry:** that day's Binance daily close.
- **Outcome, conf28:** no new low in the next 28 days (daily lows stay
  at or above the lowest low of the prior 28 days including entry day)
  AND close higher 30 days later. This is the headline confidence.
- **Also reported:** win30 (share with close higher at +30d), median
  return +30d and +90d, missed growth (entry close vs lowest close of
  prior 28 days — how much of the bounce is already gone), adverse
  (median worst close in the next 28 days vs entry), holdout
  (conf28 on events from 2023-01-01 onward).
- **Bar for a live signal:** conf28 ≥ 60% with n ≥ 20 and holdout
  ≥ 55%. Below that: candidate at best, not a signal, no live change.
- **Price data:** Binance daily 2017-08-17..2026-12-06 (this run).

## Hypotheses

### H1. Coinbase volume share

US buyers return first → Coinbase volume spikes, or Coinbase's share
of Coinbase+Binance volume rises → we buy that close → expect no new
low in 28 days and price higher in a month.

- Source: Coinbase Exchange BTC-USD candles (daily from 2017-08-01,
  hourly from 2020-01-01), Binance spot klines for share.
- Rules: daily volume >2× / >3× its 30-day mean on an up day; daily
  share >1.5× / >2× its 30-day mean share; share 7-day mean >1.5×
  prior 30 days (share rising); hourly volume >2× previous-24h mean
  on an up hour; hourly share >1.5× / >2× previous-24h mean share.

### H2. Open-interest reset

Leveraged longs are flushed out, open interest drops hard → the
forced selling is done → we buy that close → expect no new low and
price higher in a month. Variant: funding capitulation cross within
7 days after the OI drop confirms shorts capitulated too.

- Source: Gate.io contract_stats daily OI, 2023-10-11..2026-12-07
  (1,154 days, one venue). Binance OI history API is geo-blocked
  (451), Bybit returns 403. Correction from the Dec 7 verification
  rerun: Binance Vision daily metrics dumps
  (`data.binance.vision/.../futures/um/daily/metrics/BTCUSDT/`) work
  keyless back to 2020-09-01; the same rules on that longer history
  are worse (USD 1d < −10%: 29.6% (8/27), holdout 36.4%; best
  n≥20 cell 38.5%), so thin n was not hiding a signal.
- Rules: OI in USD drops < −10% / −15% / −20% in 1 day, < −20% /
  −30% in 7 days; OI in BTC terms drops < −20% in 7 days; funding
  cross within 7 days after a 7-day OI drop < −20%.

### H3. Long liquidations flush

A spike of long liquidations marks capitulation → we buy that close
→ expect no new low and price higher in a month.

- Source: same Gate.io series (long_liq_usd), 2023-10-11 onward.
- Rules: daily long liquidations >3× / >5× their trailing 30-day
  median.

### H4. Options: DVOL spike/fade, put-call skew

Options fear spikes then fades → panic is over → we buy → expect no
new low and price higher in a month.

- Source: Deribit DVOL daily, 2021-03-24..2026-12-07.
- Rules: DVOL first cross above 80 / 100; DVOL fade (above 80 in
  prior 28 days, now below 70% of that maximum); DVOL spike +50%
  in 7 days.
- Put-call skew: **data gap** — no ready keyless history series,
  not tested. (Deribit chart data does serve expired instruments,
  so skew is reconstructable in principle, but last-trade closes are
  stale/noisy exactly on volatile days; that reconstruction would
  need its own validation before any number could be quoted.)

### H5. Stablecoin supply growth

New stablecoins minted = new cash entering crypto → we buy when
supply growth crosses a threshold → expect no new low and price
higher in a month.

- Source: DefiLlama total peggedUSD supply, 2017-11-29..2026-12-07.
- Rules: supply growth >1% / >2% in 7 days, >2% / >5% in 30 days,
  first crossing.

### H6. ETF flows

Spot ETF inflows turn positive → institutional buying returns → we
buy → expect no new low and price higher in a month.

- Source: TFTC tracker `tftc.io/bitcoin-etf-flows/data.json`
  (keyless, CC BY 4.0, daily net flow 2024-01-11..2026-12-04,
  cross-checked against the CoinBoss keyless API — same dates, max
  daily diff $3.6M). Farside itself is Cloudflare-blocked from this
  VM; the xoomar API starts 2026-08-20, 3 funds — too short.
  (Correction Dec 7: the original round called this a data gap;
  the TFTC/CoinBoss histories existed and are now tested.)
- Rules: first inflow session after ≥5 outflow sessions; 5-session
  cumulative flow first cross >$500M / >$1B; inflow streak reaches
  3 / 5 sessions. Entry lagged 1 calendar day (flow for a session
  is published after the US close). All events are 2024+, so
  holdout = overall; no true out-of-sample split exists.

### H7. Exchange netflows and active addresses

Coins leave exchanges (outflow > inflow) = holders moving to cold
storage, not selling → we buy → expect no new low and price higher
in a month. Variant: active addresses spike = users returning.

- Source: CoinMetrics community FlowInExUSD / FlowOutExUSD /
  AdrActCnt, 2017-08-01..2026-12-06, lagged 1 day (no lookahead).
- Rules: net outflow >2× / >3× the 30-day median absolute net flow;
  7-day cumulative net outflow > 0 (first day); active addresses
  >1.5× / >2× their 30-day mean.

## Results (rerun 2026-12-07, `python3 scripts/new_ideas.py`)

conf28 = no new low in 28d + higher close at +30d. Holdout = conf28
on events from 2023 onward.

| Rule | conf28 | win30 | med +30d | med +90d | missed | adverse | holdout |
|---|---:|---:|---:|---:|---:|---:|---:|
| Coinbase daily volume >2× 30d mean, up day | 50.0% (17/34) | 52.9% | +1.5% | +7.6% | +10.5% | −6.1% | 41.7% (5/12) |
| Coinbase daily volume >3× 30d mean, up day | 61.5% (8/13) | 61.5% | +12.8% | +22.4% | +12.2% | −3.6% | 66.7% (2/3) |
| Coinbase share >1.5× 30d mean share | 33.3% (4/12) | 66.7% | +7.1% | +0.3% | +5.1% | −6.5% | 0.0% (0/2) |
| Coinbase share >2× 30d mean share | 100.0% (2/2) | 100.0% | +6.4% | +11.7% | +23.7% | +1.6% | 100.0% (1/1) |
| Coinbase share 7d mean >1.5× prior 30d | 33.3% (1/3) | 33.3% | −1.7% | +6.0% | +12.4% | −2.7% | 0.0% (0/1) |
| Coinbase hourly volume >2× prev24h, up hour | 39.4% (26/66) | 57.6% | +3.4% | +8.5% | +5.8% | −7.0% | 38.2% (13/34) |
| Coinbase hourly share >2× prev24h | 44.2% (23/52) | 63.5% | +2.6% | +7.1% | +3.4% | −4.5% | 42.9% (12/28) |
| Coinbase hourly share >1.5× prev24h | 48.6% (34/70) | 64.3% | +2.5% | +6.8% | +6.1% | −4.0% | 44.4% (16/36) |
| OI USD drop 1d < −10% | 45.5% (5/11) | 54.5% | +4.1% | +9.7% | +5.0% | −4.5% | 45.5% (5/11) |
| OI USD drop 1d < −15% | 42.9% (3/7) | 71.4% | +6.4% | +22.5% | +2.3% | −4.5% | 42.9% (3/7) |
| OI USD drop 1d < −20% | 100.0% (1/1) | 100.0% | +9.2% | +54.2% | +17.1% | −4.5% | 100.0% (1/1) |
| OI USD drop 7d < −20% | 22.2% (2/9) | 77.8% | +6.9% | +27.2% | +0.5% | −7.2% | 22.2% (2/9) |
| OI USD drop 7d < −30% | 50.0% (1/2) | 100.0% | +2.7% | +21.0% | −0.8% | −1.1% | 50.0% (1/2) |
| OI in BTC terms drop 7d < −20% | 20.0% (1/5) | 60.0% | +2.6% | +27.4% | +3.6% | −9.0% | 20.0% (1/5) |
| Long liquidations >3× 30d median (Gate) | 34.8% (8/23) | 65.2% | +8.5% | +6.1% | +3.2% | −4.3% | 34.8% (8/23) |
| Long liquidations >5× 30d median (Gate) | 20.0% (4/20) | 55.0% | +2.8% | −6.4% | +0.1% | −7.4% | 20.0% (4/20) |
| Funding cross alone (daily entry, reference) | 48.3% (14/29) | 62.1% | +3.8% | +15.9% | +7.5% | −5.6% | 46.7% (7/15) |
| Funding cross within 7d after OI 7d drop < −20% | 20.0% (1/5) | 40.0% | −1.8% | +22.5% | +2.3% | −8.7% | 20.0% (1/5) |
| DVOL first cross above 80 | 20.0% (2/10) | 50.0% | −0.9% | −19.2% | −0.6% | −4.0% | 0.0% (0/1) |
| DVOL first cross above 100 | 0.0% (0/6) | 16.7% | −5.2% | +9.0% | −4.0% | −9.8% | n=0 |
| DVOL fade: >80 in prior 28d, now <70% of max | 20.0% (1/5) | 40.0% | −0.5% | +14.7% | +10.8% | −8.9% | 0.0% (0/1) |
| DVOL spike +50% in 7d | 20.0% (1/5) | 60.0% | +3.9% | +29.5% | −14.0% | −1.3% | 50.0% (1/2) |
| Stablecoin supply growth 7d > 1% | 37.5% (15/40) | 55.0% | +1.3% | +18.6% | +6.8% | −4.9% | 36.4% (4/11) |
| Stablecoin supply growth 7d > 2% | 44.4% (12/27) | 55.6% | +1.2% | +12.3% | +6.4% | −5.1% | 33.3% (1/3) |
| Stablecoin supply growth 30d > 2% | 61.5% (8/13) | 69.2% | +7.0% | +22.5% | +7.8% | −2.8% | 66.7% (4/6) |
| Stablecoin supply growth 30d > 5% | 44.4% (4/9) | 55.6% | +1.2% | +6.4% | +6.4% | −12.7% | 0.0% (0/1) |
| ETF first inflow after ≥5 outflow sessions | 25.0% (2/8) | 62.5% | +4.5% | +13.2% | +2.3% | −6.1% | = overall |
| ETF 5-session cumulative flow first cross >$500M | 42.9% (6/14) | 71.4% | +4.9% | +9.5% | +8.8% | −5.2% | = overall |
| ETF 5-session cumulative flow first cross >$1B | 33.3% (3/9) | 55.6% | +0.2% | +4.5% | +9.6% | −3.5% | = overall |
| ETF inflow streak reaches 3 sessions | 53.3% (8/15) | 73.3% | +4.2% | +9.8% | +7.2% | −5.8% | = overall |
| ETF inflow streak reaches 5 sessions | 63.6% (7/11) | 81.8% | +4.5% | +12.5% | +11.8% | −7.3% | = overall |
| Net exchange outflow >2× 30d median \|net\| | 43.5% (30/69) | 59.4% | +2.2% | −2.9% | +7.1% | −5.5% | 34.6% (9/26) |
| Net exchange outflow >3× 30d median \|net\| | 36.5% (19/52) | 50.0% | +0.1% | +3.4% | +7.9% | −5.9% | 27.3% (6/22) |
| 7d cumulative net outflow > 0 (first day) | 45.5% (30/66) | 62.1% | +4.1% | −3.1% | +6.9% | −5.4% | 41.7% (10/24) |
| Active addresses >1.5× 30d mean | 100.0% (2/2) | 100.0% | +13.3% | +11.9% | +3.5% | −0.5% | 100.0% (1/1) |
| Active addresses >2× 30d mean | n=0 | — | — | — | — | — | — |

## Verdict per hypothesis

- **H1 Coinbase volume share — does not clear the bar.** Best real
  sample: hourly share >1.5× at 48.6% (34/70), holdout 44.4%.
  Daily volume >3× on an up day is 61.5% but n=13 and missed
  +12.2% — candidate only, same class as interest-returned.
  Share-rising daily is 33.3% (1/3).
- **H2 Open-interest reset — does not clear the bar.** Best cell
  45.5% (5/11); deeper/longer drops are 20–50% at n=1–9. Adding a
  funding cross after the OI drop hurts: 20.0% (1/5) vs 48.3%
  (14/29) for the cross alone in this scoring. On Binance Vision
  OI back to 2020-09 the same rules are worse (best n≥20 cell
  38.5%); an OI flush describes the fall, it does not end it.
- **H3 Long liquidations flush — dead.** 34.8% (8/23) at >3×,
  20.0% (4/20) at >5×: bigger flush, worse outcome. A liquidation
  spike describes the fall, it does not end it.
- **H4 DVOL — dead.** Cross above 80: 20.0% (2/10); above 100:
  0.0% (0/6); fade and spike both 20.0% (1/5). Put-call skew not
  tested, data gap.
- **H5 Stablecoin supply growth — candidate only.** +2% in 30 days
  is 61.5% (8/13), holdout 66.7% (4/6), missed +7.8% — above 60%
  but n=13, below the n≥20 bar. Faster windows are worse
  (37.5–44.4%), and +5%/30d drops to 44.4% (4/9).
- **H6 ETF flows — does not clear the bar.** First inflow after an
  outflow flush is the worst cell, 25.0% (2/8). Confirmation
  improves with streak length (3 sessions 53.3% (8/15), 5 sessions
  63.6% (7/11)) but arrives late, missed +11.8% — candidate only,
  same late-confirmation class as interest-returned. Bigger 5-day
  money is worse ($500M 42.9% → $1B 33.3%). History starts 2024,
  so n≥20 is unreachable for this family yet.
- **H7 Exchange netflows / active addresses — does not clear the
  bar.** Net outflows 36.5–45.5% at n=52–69, holdouts 27.3–41.7%.
  Active addresses >1.5× fired twice in the whole history.

## Conclusion

Nothing clears the bar (conf28 ≥ 60%, n ≥ 20, holdout ≥ 55%). Three
small-n cells above 60% — stablecoin supply +2%/30d and Coinbase
daily volume >3× on an up day (both 61.5%, n=13) and ETF inflow
streak of 5 sessions (63.6%, n=11) — are candidates to watch, not
signals. Independent per-family verification reruns on 2026-12-07
reproduced every number in the table exactly; the corrections were
the H2 Binance-dump history, the H4 skew wording, and H6 ETF flows
moving from "data gap" to tested.
No live alert changes. Entry stays DCA by calendar at depth; the
knife still forbids lump sum; funding cross includes attention;
interest-returned confirms late on a small sample.
