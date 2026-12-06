# btc-dip-backtests

Backtests for buying a falling Bitcoin: which signals work, which don't,
and how to deploy cash into a dip. Companion repo to the article
«Как покупать падающий биткоин» (Substack draft, Dec 2026).

Every script is stdlib-only Python 3, keyless, and downloads its own data
(cached in `~/.cache/btc-dip-backtests/`). No API keys anywhere.

## Results in one table

| Test | Result | n |
|---|---|---|
| Knife week (loc<0.33 in a drawdown gate) → new low in 28d | **83.9%** Bitstamp 2014–2026, **87.4%** Binance 2017–2026 | 112 / 87 |
| Control loc>0.67, same gate → new low in 28d | 38.1% / 38.9% | 147 / 113 |
| Interest returned (loc>0.67 + value zone ≥2/4) → no new low 4w, higher close | 60.9% Bitstamp, 72.7% Binance | 23 / 11 |
| Turn signal latency: bounce already missed | median +10.2% | 73 |
| Funding capitulation cross → price higher in 30d | 72.5%, median +4.50% | 109 |
| Funding above baseline, 48h streak → higher in 30d | 37.5% (base rate 55.2%) | 40 |
| Coinbase premium >0 for 24h → strict reversal B 72h (no new 72h low, close up) | 46.0% | 289 |
| Volume spike 2×, 2 consecutive hours → strict reversal B 72h | 47.9% | 461 |
| Cost-basis ladder STH/realized/LTH, value at +180d (median) | **+6.3%** ($106,285 of $100k, 100% deployed) | 10 episodes |
| Ladder step −12.5% ×5, value at +180d (median, incl. cash) | **+3.8%** ($103,781, $60k deployed) | 10 episodes |
| DCA 10 weeks, same | −13.2% | 10 episodes |
| Lump sum at episode start, same | −17.3% | 10 episodes |

Signal bar used throughout: ≥75% success, n≥20, checked on holdout.
Only the knife detector clears it.

## Scripts

```bash
python3 scripts/knife.py --csv data/knife_weeks.csv
python3 scripts/allocation.py --csv data/allocation_episodes.csv --sweep --cost-basis
python3 scripts/latency.py
python3 scripts/interest.py            # --source binance for 2017+ variant
python3 scripts/funding.py
python3 scripts/premium_volume.py      # --start-year to shorten the window
python3 scripts/charts.py --out charts # audit charts (needs matplotlib)
```

- `knife.py` — weak weekly close vs new low; run-length and drawdown-depth
  splits; loc>0.67 control. Bitstamp BTC/USD from 2014, Binance BTCUSDT
  from 2017.
- `allocation.py` — ladder of limit levels vs weekly DCA vs lump sum.
  Episode = first close ≤62% of trailing 364-day max (`--anchor`),
  total `--total` (default 100000, article example size). `--cost-basis`
  adds STH/realized/LTH and MVRV-band ladders (CoinMetrics + Bitview).
- `latency.py` — how much of the bounce a loc>0.67 turn signal misses;
  entry price vs episode low for lump / ladder / turn-signal entries.
- `interest.py` — loc>0.67 + value zone (MVRV, Puell, supply in profit,
  price vs realized price; CoinMetrics + Bitview).
- `funding.py` — Binance perp funding: capitulation cross, deep-negative,
  above-baseline streaks. Monthly dumps from data.binance.vision.
- `premium_volume.py` — Coinbase premium streaks and Binance taker-buy
  volume spikes, hourly.

## Definitions

- Weeks are Sat–Fri built from UTC daily bars. Incomplete week excluded.
- `loc = (close − week_low) / (week_high − week_low)`.
- Knife gate: close ≤ −10% from trailing 364-day max close, OR close below
  a falling 210-day MA. Trailing data only, no lookahead.
- Allocation value includes unspent cash at par. Ladder fills assume
  execution exactly at the level on a daily-low touch.
- Funding entry = spot close of the hour at/after the signal; win = forward
  return > 0. First-completion counting.

## Data sources (all keyless)

Binance spot/funding (data-api.binance.vision, data.binance.vision dumps),
Bitstamp public API, Coinbase Exchange public API, CoinMetrics community,
Bitview. Every request sends a non-default User-Agent; bare urllib UA is
403-blocked by several of these endpoints.

## Caveats

- Allocation episodes: n=10. Interest signals: n=11–23 depending on venue
  and zone construction. Knife run-length cells beyond k=2: n=2–11.
- No fees, spread, or slippage anywhere.
- UTC daily closes differ from any single venue's close; loc near the 0.33
  threshold can flip on venue choice.
- Part of the ladder's edge is unspent cash in episodes that kept falling
  (median deployed ~60%).
- Past episodes cluster in a few bear markets; they are not independent draws.

## Charts

`charts/` — one audit chart per hypothesis (price history, every signal
case marked and colored by outcome, n and headline rate on-chart):
`knife.png`, `interest.png`, `allocation.png`, `funding.png`,
`premium.png`, `volume.png`, plus net-worth curves for the $100,000
example: `networth_current.png` (from first close <=60,000, 2026-11-20)
and `networth_history.png` (median + IQR over 10 episodes, aligned by
days since start). Regenerate with `python3 scripts/charts.py --out charts`
(requires matplotlib).

## Data files

- `data/knife_weeks.csv` — every Binance knife week: date, close, low/high,
  loc, run length, new-low flag, +30d/+90d returns.
- `data/allocation_episodes.csv` — all 10 episodes × strategies: deployed,
  average entry, value at +90d/+180d.
