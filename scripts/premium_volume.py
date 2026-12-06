#!/usr/bin/env python3
"""Coinbase premium streak + Binance volume-spike backtest (keyless, stdlib).

Data (public, no API key):
  * Coinbase BTC-USD hourly candles from api.exchange.coinbase.com
    (granularity=3600, max 300 candles/request;
    each candle is [time, low, high, open, close, volume]).
  * Binance spot BTCUSDT hourly klines from data-api.binance.vision
    (open = field 1, low = field 3, close = field 4,
     taker-buy base volume = field 9).
    Only completed hours are kept (the in-progress hour is dropped).

Both series are cached under ~/.cache/btc-dip-backtests/ (override with
--cache-dir); reruns only fetch the missing head/tail. The Binance cache
file/format is shared with funding.py. Every HTTP request sends a
non-default User-Agent: bare urllib's UA is rejected with 403 by some of
these endpoints.

Method:
  * Series are aligned on the hour (intersection); hours missing from
    either venue are dropped, and streaks require consecutive hours.
  * Premium = (Coinbase close - Binance close) / Binance close.
  * Entry = Binance close at the signal hour.
  * Strict reversal (the scored outcome): no hourly low below the
    entry hour's low during the next 72 hours (hours entry+1..entry+72,
    Binance lows) AND the close at entry+72h is above the entry close.
    Fires whose entry+72h candle does not exist yet (or fell in an
    exchange outage) are not scored; they still count in "fires".
    Hours missing from outages inside the window are absent from the
    minimum-low check.
    A second, looser variant is printed alongside ("strict rev B"):
    no hourly low below the minimum low of the 72 hours before/at
    entry (i.e. no new 72h low) AND the same +72h close condition.
    The two definitions give very different rates -- the entry-hour
    low is broken by ordinary noise within 72h, the prior-72h low
    usually is not -- so both are shown rather than picking silently.
  * First-completion counting: a rule fires once when its condition first
    becomes true, not on every subsequent hour it stays true. For the
    combined rule the condition is "(premium > 0 for the last 3 hours)
    AND (volume spike this hour)", firing the first hour both hold.
  * Split: main = signal before 2023-01-01 UTC, holdout = from 2023-01-01.

Rules:
  a) Premium > 0 streaks of 3h and 24h (fire when the streak completes).
  b) Volume spike: this hour's taker-buy volume > 2x the mean taker-buy
     volume of the previous 24 hours AND the hour closed up
     (close > open); also 2 consecutive such hours.
  c) Premium-3h condition AND volume spike in the same hour.

The plain "+72h close above entry" rate is printed alongside the strict
reversal rate for context.

Usage: python3 premium_volume.py [--start-year YYYY] [--cache-dir DIR]
                                 [--refresh]
Default window starts 2020-01-01; --start-year shortens it (the cache
still holds the full series, so a shorter window reruns instantly).
"""

import argparse
import bisect
import concurrent.futures
import csv
import json
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

UA = {"User-Agent": "btc-dip-backtests/1.0"}
COINBASE_URL = "https://api.exchange.coinbase.com/products/BTC-USD/candles"
KLINES_URL = "https://data-api.binance.vision/api/v3/klines"
HOUR = 3600
SPLIT_TS = int(datetime(2023, 1, 1, tzinfo=timezone.utc).timestamp())


def http_get(url, timeout=60, retries=4):
    """GET with a non-default UA; retry transient failures with backoff."""
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504):
                raise
            last = e
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            last = e
        time.sleep(2 ** attempt)
    raise last


# --------------------------------------------------------------------------
# Data loading (cached)
# --------------------------------------------------------------------------

def load_binance_hourly(cache_dir, start_ts, refresh=False):
    """Return sorted [(ts, open, high, low, close, volume, taker_buy), ...].

    Shared cache format with funding.py: binance_btcusdt_1h.csv with header
    open_time_ms,open,high,low,close,volume,taker_buy_volume
    """
    path = cache_dir / "binance_btcusdt_1h.csv"
    rows = {}
    if path.exists() and not refresh:
        with path.open(newline="") as f:
            for r in csv.DictReader(f):
                ts = int(r["open_time_ms"]) // 1000
                rows[ts] = (
                    ts, float(r["open"]), float(r["high"]), float(r["low"]),
                    float(r["close"]), float(r["volume"]),
                    float(r["taker_buy_volume"]),
                )
    now_hour = int(time.time()) // HOUR * HOUR  # drop the in-progress hour
    # Fetch any missing head (cache starts after the requested start) and
    # the missing tail up to the last completed hour.
    spans = []
    if not rows:
        spans.append((start_ts, now_hour))
    else:
        if min(rows) > start_ts:
            spans.append((start_ts, min(rows)))
        if max(rows) + HOUR < now_hour:
            spans.append((max(rows) + HOUR, now_hour))
    # Paginate in 1000-candle (1000h) chunks; chunk start times are known
    # up front, so fetch them concurrently.
    chunk_starts = []
    for span_start, span_end in spans:
        chunk_starts.extend(range(span_start, span_end, 1000 * HOUR))

    def fetch_chunk(chunk_start):
        url = (f"{KLINES_URL}?symbol=BTCUSDT&interval=1h&limit=1000"
               f"&startTime={chunk_start * 1000}")
        return json.loads(http_get(url))

    fetched = 0
    if chunk_starts:
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            for batch in pool.map(fetch_chunk, chunk_starts):
                for k in batch:
                    ts = int(k[0]) // 1000
                    if ts < now_hour:
                        rows[ts] = (ts, float(k[1]), float(k[2]),
                                    float(k[3]), float(k[4]),
                                    float(k[5]), float(k[9]))
                fetched += len(batch)
    if fetched or refresh:
        tmp = path.with_suffix(".csv.tmp")
        with tmp.open("w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["open_time_ms", "open", "high", "low", "close",
                        "volume", "taker_buy_volume"])
            for ts in sorted(rows):
                r = rows[ts]
                w.writerow([ts * 1000, r[1], r[2], r[3], r[4], r[5], r[6]])
        tmp.replace(path)
    return [rows[ts] for ts in sorted(rows) if ts >= start_ts]


def load_coinbase_hourly(cache_dir, start_ts, refresh=False):
    """Return {ts: close} for Coinbase BTC-USD hourly candles.

    Cache: coinbase_btcusd_1h.csv with header time_s,low,high,open,close,volume
    """
    path = cache_dir / "coinbase_btcusd_1h.csv"
    rows = {}
    if path.exists() and not refresh:
        with path.open(newline="") as f:
            for r in csv.DictReader(f):
                ts = int(r["time_s"])
                rows[ts] = (ts, float(r["low"]), float(r["high"]),
                            float(r["open"]), float(r["close"]),
                            float(r["volume"]))
    now_hour = int(time.time()) // HOUR * HOUR
    spans = []
    if not rows:
        spans.append((start_ts, now_hour))
    else:
        if min(rows) > start_ts:
            spans.append((start_ts, min(rows)))
        if max(rows) + HOUR < now_hour:
            spans.append((max(rows) + HOUR, now_hour))
    # Coinbase returns at most 300 candles per request. Chunk start/end
    # times are known up front, so fetch chunks concurrently (5 workers
    # stays under Coinbase's public rate limit; 429s retry with backoff).
    chunks = []
    for span_start, span_end in spans:
        t = span_start
        while t < span_end:
            end = min(t + 300 * HOUR, span_end)
            chunks.append((t, end))
            t = end

    def fetch_chunk(chunk):
        t, end = chunk
        iso = lambda s: datetime.fromtimestamp(s, timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%SZ")
        url = (f"{COINBASE_URL}?granularity=3600"
               f"&start={iso(t)}&end={iso(end)}")
        return json.loads(http_get(url))

    fetched = 0
    if chunks:
        with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
            for batch in pool.map(fetch_chunk, chunks):
                for c in batch:  # [time, low, high, open, close, volume]
                    ts = int(c[0])
                    if ts < now_hour:
                        rows[ts] = (ts, float(c[1]), float(c[2]),
                                    float(c[3]), float(c[4]),
                                    float(c[5]))
                fetched += len(batch)
    if fetched or refresh:
        tmp = path.with_suffix(".csv.tmp")
        with tmp.open("w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["time_s", "low", "high", "open", "close", "volume"])
            for ts in sorted(rows):
                w.writerow(rows[ts])
        tmp.replace(path)
    return {ts: r[4] for ts, r in rows.items() if ts >= start_ts}


# --------------------------------------------------------------------------
# Scoring
# --------------------------------------------------------------------------

def find_fires(aligned):
    """aligned: [(ts, binance_open, binance_low, binance_close,
                  taker_buy, premium), ...] sorted by ts.

    Returns {rule_name: [index into aligned, ...]} (first-completion).
    """
    n = len(aligned)
    ts = [a[0] for a in aligned]

    def consecutive_hours(i, count):
        return (i - count + 1 >= 0
                and ts[i] - ts[i - count + 1] == (count - 1) * HOUR)

    # Premium > 0 run length ending at i (0 if premium <= 0 or gap).
    prem_run = [0] * n
    for i in range(n):
        if aligned[i][5] > 0:
            if i > 0 and ts[i] - ts[i - 1] == HOUR:
                prem_run[i] = prem_run[i - 1] + 1
            else:
                prem_run[i] = 1

    # Volume spike at i: taker-buy > 2x mean of previous 24h, closed up.
    spike = [False] * n
    for i in range(n):
        if not consecutive_hours(i, 25):
            continue
        prev_mean = sum(aligned[j][4] for j in range(i - 24, i)) / 24
        spike[i] = aligned[i][4] > 2 * prev_mean and aligned[i][3] > aligned[i][1]

    fires = {
        "premium >0 3h": [],
        "premium >0 24h": [],
        "volume spike 2x": [],
        "volume spike 2x x2h": [],
        "premium 3h + volume": [],
    }
    combo_prev = False
    for i in range(n):
        if prem_run[i] == 3:
            fires["premium >0 3h"].append(i)
        if prem_run[i] == 24:
            fires["premium >0 24h"].append(i)
        if spike[i] and not (i > 0 and spike[i - 1]
                             and ts[i] - ts[i - 1] == HOUR):
            fires["volume spike 2x"].append(i)
        if (spike[i] and i > 0 and spike[i - 1]
                and ts[i] - ts[i - 1] == HOUR
                and not (i > 1 and spike[i - 2]
                         and ts[i - 1] - ts[i - 2] == HOUR)):
            fires["volume spike 2x x2h"].append(i)
        combo = prem_run[i] >= 3 and spike[i]
        if combo and not combo_prev:
            fires["premium 3h + volume"].append(i)
        combo_prev = combo
    return fires


def score(indices, aligned, binance_ts, binance_index, binance_low,
          binance_close, split=None):
    """Strict-reversal rate for one rule / split.

    Forward window uses the full Binance series (not just aligned hours):
    no low below the entry hour's low in entry+1..entry+72 and the close
    at entry+72 above the entry close. Variant B replaces the entry-hour
    low with the minimum low of the 72 hours before/at entry.
    """
    fires = scored = strict = strict_b = up72 = 0
    for i in indices:
        ts, _open, entry_low, entry_close = (aligned[i][0], aligned[i][1],
                                             aligned[i][2], aligned[i][3])
        if split == "main" and ts >= SPLIT_TS:
            continue
        if split == "holdout" and ts < SPLIT_TS:
            continue
        fires += 1
        j = binance_index.get(ts)
        k = binance_index.get(ts + 72 * HOUR)
        if j is None or k is None:
            continue
        scored += 1
        # Lows over the hours (entry, entry+72h] by timestamp; hours
        # missing from exchange outages are absent from the minimum.
        end = bisect.bisect_right(binance_ts, ts + 72 * HOUR)
        future_min = min(binance_low[j + 1:end])
        close_up = binance_close[k] > entry_close
        strict += future_min >= entry_low and close_up
        prior72_min = min(binance_low[max(0, j - 71):j + 1])
        strict_b += future_min >= prior72_min and close_up
        up72 += close_up
    def pct(x):
        return f"{100 * x / scored:.1f}%" if scored else "n/a"
    return fires, scored, pct(strict), pct(strict_b), pct(up72), strict


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--start-year", type=int, default=2020,
                    help="first year of the window (default 2020)")
    ap.add_argument("--cache-dir", default="~/.cache/btc-dip-backtests")
    ap.add_argument("--refresh", action="store_true",
                    help="re-download instead of using the cache")
    args = ap.parse_args()
    cache_dir = Path(args.cache_dir).expanduser()
    cache_dir.mkdir(parents=True, exist_ok=True)
    start_ts = int(datetime(args.start_year, 1, 1,
                            tzinfo=timezone.utc).timestamp())

    binance = load_binance_hourly(cache_dir, start_ts, args.refresh)
    coinbase_close = load_coinbase_hourly(cache_dir, start_ts, args.refresh)
    aligned = []
    for ts, o, _h, low, close, _vol, taker_buy in binance:
        cb = coinbase_close.get(ts)
        if cb is not None:
            aligned.append((ts, o, low, close, taker_buy,
                            (cb - close) / close))
    if not aligned:
        print("no aligned hours; check network / start year", file=sys.stderr)
        return 1
    binance_ts = [c[0] for c in binance]
    binance_index = {c[0]: i for i, c in enumerate(binance)}
    binance_low = [c[3] for c in binance]
    binance_close = [c[4] for c in binance]
    fmt = lambda ts: datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d")
    print("Coinbase premium streak + Binance volume spike test")
    print(f"aligned hours: {len(aligned)}  {fmt(aligned[0][0])} .. "
          f"{fmt(aligned[-1][0])}  (Binance hours: {len(binance)}, "
          f"Coinbase hours: {len(coinbase_close)})")
    print("entry = Binance close at signal hour; strict reversal = no low "
          "below entry-hour low in next 72h AND +72h close > entry close;")
    print("strict rev B = same, but low reference is the min low of the "
          "72h before/at entry (no new 72h low);")
    print("main = signal < 2023-01-01, holdout = >= 2023-01-01\n")

    fires = find_fires(aligned)
    header = (f"{'rule':<24} {'split':<8} {'fires':>6} {'n':>6} "
              f"{'strict rev':>11} {'strict rev B':>13} {'+72h up':>8}  "
              f"strict wins")
    print(header)
    print("-" * len(header))
    for rule, indices in fires.items():
        for split in (None, "main", "holdout"):
            f, n, strict_pct, strict_b_pct, up_pct, wins = score(
                indices, aligned, binance_ts, binance_index, binance_low,
                binance_close, split)
            print(f"{rule:<24} {split or 'all':<8} {f:>6} {n:>6} "
                  f"{strict_pct:>11} {strict_b_pct:>13} {up_pct:>8}  "
                  f"{wins}/{n}")
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
