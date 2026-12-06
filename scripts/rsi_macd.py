#!/usr/bin/env python3
"""RSI / MACD as entry filters: do they sharpen the signals that work?

Keyless, stdlib only. Reuses the data paths of funding.py (Binance 8h
funding dumps + hourly spot) and premium_volume.py (Coinbase premium),
plus Binance daily closes from common.py for the indicators.

Indicators (daily, Binance spot closes, UTC):
  * RSI(14), Wilder smoothing.
  * MACD(12, 26, 9): EMA12 - EMA26, signal = EMA9 of MACD,
    histogram = MACD - signal.
At any hourly signal the indicator value is taken from the last
COMPLETED daily bar (the day before the signal's UTC date), so there
is no lookahead into the still-forming day.

Tests:
  1. Funding capitulation cross (funding < 0 for >= 3 x 8h periods,
     then >= 0; entry = spot close of the hour at/after the cross,
     win = price higher 30 days later) alone and with filters:
     RSI < 30, RSI < 35, MACD histogram > 0, MACD histogram rising
     vs the previous day. Same entry/win convention as funding.py,
     so the unfiltered row reproduces its 72.5% (79/109).
  2. Coinbase premium > 0 for 24h (strict reversal in 72h, same
     scoring as premium_volume.py) alone and with RSI < 30 / RSI > 50.
  3. MACD latency: hourly MACD(12,26,9) bullish cross (histogram
     crosses 0 upward) while price is >= 10% below the trailing
     28-day max close. Share of the bounce already gone at the cross
     = (close at cross - min hourly low of prior 72h) /
       (close 72h after cross - same low), counted only when the
     72h move is positive.
  4. RSI alone: first day RSI < 30 of a run, and RSI crossing back
     up through 30; entry at that day's close, win = higher 30 days
     later. Split main (< 2023) / holdout (>= 2023).

Usage: python3 scripts/rsi_macd.py [--cache-dir DIR]
"""
import argparse
import bisect
import statistics
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import binance_daily
import funding as F
import premium_volume as PV

HOUR = 3600
SPLIT_TS = int(datetime(2023, 1, 1, tzinfo=timezone.utc).timestamp())


# --------------------------------------------------------------------------
# Indicators on daily closes
# --------------------------------------------------------------------------

def ema_series(values, period):
    k = 2.0 / (period + 1)
    out = [None] * len(values)
    ema = None
    for i, v in enumerate(values):
        ema = v if ema is None else v * k + ema * (1 - k)
        if i >= period - 1:
            out[i] = ema
    return out


def rsi_series(closes, period=14):
    """Wilder RSI; None until enough data."""
    out = [None] * len(closes)
    if len(closes) <= period:
        return out
    gains = losses = 0.0
    for i in range(1, period + 1):
        d = closes[i] - closes[i - 1]
        gains += max(d, 0.0)
        losses += max(-d, 0.0)
    avg_g, avg_l = gains / period, losses / period
    out[period] = 100.0 if avg_l == 0 else 100 - 100 / (1 + avg_g / avg_l)
    for i in range(period + 1, len(closes)):
        d = closes[i] - closes[i - 1]
        avg_g = (avg_g * (period - 1) + max(d, 0.0)) / period
        avg_l = (avg_l * (period - 1) + max(-d, 0.0)) / period
        out[i] = 100.0 if avg_l == 0 else 100 - 100 / (1 + avg_g / avg_l)
    return out


def macd_hist_series(closes):
    fast = ema_series(closes, 12)
    slow = ema_series(closes, 26)
    macd = [None if f is None or s is None else f - s
            for f, s in zip(fast, slow)]
    # Signal line: EMA9 over the defined MACD values.
    hist = [None] * len(closes)
    k = 2.0 / (9 + 1)
    sig = None
    seen = 0
    for i, m in enumerate(macd):
        if m is None:
            continue
        sig = m if sig is None else m * k + sig * (1 - k)
        seen += 1
        if seen >= 9:
            hist[i] = m - sig
    return hist


class DailyIndicators:
    """RSI / MACD histogram by date; lookup = last completed day."""

    def __init__(self):
        days = binance_daily()
        self.dates = [d[0] for d in days]
        self.closes = [d[3] for d in days]
        self.rsi = rsi_series(self.closes)
        self.hist = macd_hist_series(self.closes)
        self.index = {d: i for i, d in enumerate(self.dates)}

    def at_ts(self, ts):
        """(rsi, hist, hist_prev_day) from the day before ts's UTC date."""
        date = datetime.fromtimestamp(ts, timezone.utc).date()
        i = self.index.get(date - timedelta(days=1))
        if i is None or i < 1:
            return None, None, None
        return self.rsi[i], self.hist[i], self.hist[i - 1]


def rate(wins, n):
    return f"{100 * wins / n:.1f}% ({wins}/{n})" if n else "n/a"


# --------------------------------------------------------------------------
# 1. Funding capitulation cross +/- filters
# --------------------------------------------------------------------------

def funding_filters(cache_dir, ind):
    funding = F.load_funding(cache_dir)
    candles = F.load_binance_hourly(cache_dir)
    prices = F.PriceSeries(candles)
    fires = F.find_fires(funding)["capitulation cross"]

    rows = []
    for ts in fires:
        i = prices.entry_index(ts)
        if i is None:
            continue
        r30 = prices.forward_return(i, 24 * 30)
        if r30 is None:
            continue
        rsi, hist, hist_prev = ind.at_ts(ts)
        rows.append((ts, r30, rsi, hist, hist_prev))

    def show(label, sel):
        sub = [r for r in rows if sel(r)]
        wins = sum(r[1] > 0 for r in sub)
        med = (f"{100 * statistics.median([r[1] for r in sub]):+.1f}%"
               if sub else "n/a")
        print(f"  {label:<34} win+30d {rate(wins, len(sub)):<16} "
              f"median {med}")

    print("1. Funding capitulation cross, win = price higher 30d later")
    for split, lo, hi in (("main <2023", 0, SPLIT_TS),
                          ("holdout >=2023", SPLIT_TS, 1 << 62)):
        sub = [r for r in rows if lo <= r[0] < hi]
        for label, sel in (("cross alone", lambda r: True),
                           ("cross + MACD hist > 0",
                            lambda r: r[3] is not None and r[3] > 0)):
            s = [r for r in sub if sel(r)]
            print(f"  [{split}] {label:<24} "
                  f"{rate(sum(r[1] > 0 for r in s), len(s))}")
    show("cross alone", lambda r: True)
    show("cross + RSI < 30", lambda r: r[2] is not None and r[2] < 30)
    show("cross + RSI < 35", lambda r: r[2] is not None and r[2] < 35)
    show("cross + MACD hist > 0", lambda r: r[3] is not None and r[3] > 0)
    show("cross + MACD hist rising",
         lambda r: r[3] is not None and r[4] is not None and r[3] > r[4])
    rsis = [r[2] for r in rows if r[2] is not None]
    print(f"  median daily RSI at cross: {statistics.median(rsis):.1f} "
          f"(n={len(rsis)})")


# --------------------------------------------------------------------------
# 2. Coinbase premium 24h +/- RSI filters
# --------------------------------------------------------------------------

def premium_filters(cache_dir, ind):
    start_ts = int(datetime(2020, 1, 1, tzinfo=timezone.utc).timestamp())
    binance = PV.load_binance_hourly(cache_dir, start_ts)
    coinbase = PV.load_coinbase_hourly(cache_dir, start_ts)
    aligned = []
    for ts, o, _h, low, close, _vol, taker_buy in binance:
        cb = coinbase.get(ts)
        if cb is not None:
            aligned.append((ts, o, low, close, taker_buy,
                            (cb - close) / close))
    fires = PV.find_fires(aligned)["premium >0 24h"]
    b_ts = [c[0] for c in binance]
    b_index = {c[0]: i for i, c in enumerate(binance)}
    b_low = [c[3] for c in binance]
    b_close = [c[4] for c in binance]

    def show(label, indices):
        # Article headline = strict rev B (no new 72h low vs prior 72h).
        _f, n, _s, strict_b, _up, _w = PV.score(
            indices, aligned, b_ts, b_index, b_low, b_close)
        wins_b = round(float(strict_b.rstrip("%")) / 100 * n) if n else 0
        print(f"  {label:<34} strict reversal 72h {strict_b} "
              f"({wins_b}/{n})")

    print("2. Coinbase premium > 0 for 24h, strict reversal in 72h")
    show("premium 24h alone", fires)
    for label, pred in (("premium 24h + RSI < 30", lambda r: r < 30),
                        ("premium 24h + RSI > 50", lambda r: r > 50)):
        sub = []
        for i in fires:
            rsi, _h, _p = ind.at_ts(aligned[i][0])
            if rsi is not None and pred(rsi):
                sub.append(i)
        show(label, sub)


# --------------------------------------------------------------------------
# 3. MACD latency after a dip
# --------------------------------------------------------------------------

def macd_latency(cache_dir):
    candles = F.load_binance_hourly(cache_dir)
    closes = [c[4] for c in candles]
    lows = [c[3] for c in candles]
    ts = [c[0] for c in candles]
    hist = macd_hist_series(closes)
    shares = []
    for i in range(28 * 24, len(candles) - 72):
        if hist[i] is None or hist[i - 1] is None:
            continue
        if not (hist[i - 1] <= 0 < hist[i]):
            continue
        if ts[i] - ts[i - 1] != HOUR:
            continue
        trailing_max = max(closes[i - 28 * 24:i + 1])
        if closes[i] > 0.90 * trailing_max:
            continue  # not in a dip: less than 10% below 28d max
        low72 = min(lows[i - 71:i + 1])
        j = bisect.bisect_left(ts, ts[i] + 72 * HOUR)
        if j >= len(ts) or ts[j] != ts[i] + 72 * HOUR:
            continue
        move = closes[j] - low72
        if move <= 0:
            continue
        shares.append((closes[i] - low72) / move)
    shares.sort()
    med = statistics.median(shares)
    p25 = shares[len(shares) // 4]
    p75 = shares[3 * len(shares) // 4]
    print("3. Hourly MACD bullish cross in a dip (>=10% below 28d max):")
    print(f"  share of low->+72h move already gone at cross: "
          f"median {100 * med:.0f}% (p25 {100 * p25:.0f}%, "
          f"p75 {100 * p75:.0f}%, n={len(shares)})")


# --------------------------------------------------------------------------
# 4. RSI alone
# --------------------------------------------------------------------------

def rsi_alone(ind):
    print("4. Daily RSI(14) alone, entry at day close, win = higher 30d later")
    rules = {"first day RSI < 30": [], "RSI crosses up through 30": []}
    for i in range(1, len(ind.closes) - 30):
        r, r_prev = ind.rsi[i], ind.rsi[i - 1]
        if r is None or r_prev is None:
            continue
        if r < 30 <= r_prev:
            rules["first day RSI < 30"].append(i)
        if r_prev < 30 <= r:
            rules["RSI crosses up through 30"].append(i)
    for label, idxs in rules.items():
        for split, lo, hi in (("all", 0, 1 << 62),
                              ("main <2023", 0, SPLIT_TS),
                              ("holdout >=2023", SPLIT_TS, 1 << 62)):
            sub = [i for i in idxs
                   if lo <= int(datetime(ind.dates[i].year, ind.dates[i].month,
                                          ind.dates[i].day,
                                          tzinfo=timezone.utc).timestamp())
                   < hi]
            rets = [ind.closes[i + 30] / ind.closes[i] - 1 for i in sub]
            wins = sum(r > 0 for r in rets)
            med = (f"{100 * statistics.median(rets):+.1f}%"
                   if rets else "n/a")
            print(f"  {label:<28} {split:<16} win+30d "
                  f"{rate(wins, len(sub)):<16} median {med}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--cache-dir", default="~/.cache/btc-dip-backtests")
    args = ap.parse_args()
    cache_dir = Path(args.cache_dir).expanduser()
    cache_dir.mkdir(parents=True, exist_ok=True)
    ind = DailyIndicators()
    print(f"daily closes {ind.dates[0]} .. {ind.dates[-1]} "
          f"(Binance spot, UTC)\n")
    funding_filters(cache_dir, ind)
    print()
    premium_filters(cache_dir, ind)
    print()
    macd_latency(cache_dir)
    print()
    rsi_alone(ind)
    return 0


if __name__ == "__main__":
    sys.exit(main())
