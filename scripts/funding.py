#!/usr/bin/env python3
"""Binance BTCUSDT perpetual-funding capitulation backtest (keyless, stdlib only).

Data (public, no API key):
  * Funding: monthly dumps from data.binance.vision
    https://data.binance.vision/data/futures/um/monthly/fundingRate/BTCUSDT/
        BTCUSDT-fundingRate-YYYY-MM.zip
    CSV columns: calc_time (ms), funding_interval_hours, last_funding_rate.
    Months from 2020-01 through the latest complete month; 404s are skipped.
  * Price: Binance spot BTCUSDT hourly klines from data-api.binance.vision
    (close = field 4, low = field 3, taker-buy base volume = field 9).
    Only completed hours are kept (the in-progress hour is dropped).

Downloads are cached under ~/.cache/btc-dip-backtests/ (override with
--cache-dir); reruns only fetch the missing tail of the price series.
Every HTTP request sends a non-default User-Agent: bare urllib's UA is
rejected with 403 by some of these endpoints.

Method:
  * Entry = spot close of the first hourly candle starting at/after the
    funding signal time.
  * Win at horizon H = close(entry + H) / close(entry) - 1 > 0,
    for H in {72h, 7d, 30d}. A fire only counts toward a horizon if the
    candle at exactly entry + H exists, so recent fires contribute to the
    shorter horizons but not yet to +30d. The table therefore shows both
    total fires and n(+30d); win rates use each horizon's own denominator.
  * First-completion counting: a rule fires once when its condition first
    becomes true, not on every subsequent period it stays true.
  * Split: main = signal before 2023-01-01 UTC, holdout = from 2023-01-01.

Rules:
  a) Base rate: every 8h funding period.
  b) Capitulation cross: funding < 0 for >= 3 consecutive 8h periods,
     then a period with funding >= 0 (fires on that >= 0 period).
  c) Deeply negative: funding < -0.01% per 8h (rate < -0.0001),
     first period of such a run.
  d) Above-baseline streaks: funding > +0.01% per 8h (rate > 0.0001,
     the usual baseline) for 1 / 3 / 6 consecutive periods
     (labelled 8h / 24h / 48h), firing when the streak completes.
  e) New-low-first for (b): share of cross fires whose minimum hourly low
     over the 28 days after entry (hours entry+1 .. entry+672) is below
     the entry hour's low (a "lower low"), plus the median max adverse
     excursion (that minimum low / entry close - 1). A variant measured
     against the entry close instead of the entry-hour low is printed
     too. Only fires whose 28-day window is fully in the past are scored;
     the few missing hours from exchange outages inside a window are
     simply absent from the minimum.

Usage: python3 funding.py [--cache-dir DIR] [--refresh]
"""

import argparse
import bisect
import concurrent.futures
import csv
import io
import json
import statistics
import sys
import time
import urllib.error
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path

UA = {"User-Agent": "btc-dip-backtests/1.0"}
FUNDING_URL = (
    "https://data.binance.vision/data/futures/um/monthly/fundingRate/"
    "BTCUSDT/BTCUSDT-fundingRate-{ym}.zip"
)
KLINES_URL = "https://data-api.binance.vision/api/v3/klines"
START_MS = int(datetime(2020, 1, 1, tzinfo=timezone.utc).timestamp() * 1000)
SPLIT_TS = int(datetime(2023, 1, 1, tzinfo=timezone.utc).timestamp())
HOUR = 3600


def http_get(url, timeout=60, retries=3):
    """GET with a non-default UA; retry transient failures with backoff."""
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise
            last = e
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            last = e
        time.sleep(2 ** attempt)
    raise last


# --------------------------------------------------------------------------
# Data loading (cached)
# --------------------------------------------------------------------------

def load_funding(cache_dir, refresh=False):
    """Return sorted [(ts_seconds, rate), ...] on the 8h funding grid."""
    now = datetime.now(timezone.utc)
    # Latest complete month = the month before the current one.
    end_y, end_m = (now.year, now.month - 1) if now.month > 1 else (now.year - 1, 12)
    months = []
    y, m = 2020, 1
    while (y, m) <= (end_y, end_m):
        months.append(f"{y:04d}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)

    def fetch_month(ym):
        path = cache_dir / f"BTCUSDT-fundingRate-{ym}.zip"
        if not refresh and path.exists():
            return ym, None
        try:
            return ym, http_get(FUNDING_URL.format(ym=ym))
        except urllib.error.HTTPError as e:
            if e.code == 404:
                print(f"  funding {ym}: 404, skipped", file=sys.stderr)
                return ym, None
            raise

    # Monthly dumps are independent; fetch them concurrently.
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        for ym, blob in pool.map(fetch_month, months):
            if blob is not None:
                path = cache_dir / f"BTCUSDT-fundingRate-{ym}.zip"
                tmp = path.with_suffix(".zip.tmp")
                tmp.write_bytes(blob)
                tmp.replace(path)

    by_ts = {}
    for ym in months:
        path = cache_dir / f"BTCUSDT-fundingRate-{ym}.zip"
        if path.exists():
            with zipfile.ZipFile(path) as zf:
                name = zf.namelist()[0]
                text = zf.read(name).decode()
            for row in csv.DictReader(io.StringIO(text)):
                # calc_time is occasionally off by 1ms; round to the hour.
                ts = int(round(int(row["calc_time"]) / 3_600_000)) * HOUR
                by_ts[ts] = float(row["last_funding_rate"])
    return sorted(by_ts.items())


def load_binance_hourly(cache_dir, refresh=False):
    """Return sorted [(ts, open, high, low, close, volume, taker_buy), ...].

    Shared cache format with premium_volume.py:
    binance_btcusdt_1h.csv with header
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
    start_ts = max(rows) + HOUR if rows else START_MS // 1000
    # Paginate in 1000-candle (1000h) chunks; chunks are independent
    # because their start times are known up front, so fetch concurrently.
    chunk_starts = list(range(start_ts, now_hour, 1000 * HOUR))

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
    return [rows[ts] for ts in sorted(rows)]


# --------------------------------------------------------------------------
# Scoring
# --------------------------------------------------------------------------

class PriceSeries:
    def __init__(self, candles):
        self.ts = [c[0] for c in candles]
        self.low = [c[3] for c in candles]
        self.close = [c[4] for c in candles]
        self.index = {t: i for i, t in enumerate(self.ts)}

    def entry_index(self, signal_ts):
        """First hourly candle starting at/after the signal time."""
        i = bisect.bisect_left(self.ts, signal_ts)
        return i if i < len(self.ts) else None

    def forward_return(self, i, hours):
        j = self.index.get(self.ts[i] + hours * HOUR)
        if j is None:
            return None
        return self.close[j] / self.close[i] - 1.0


def consecutive(funding, i, count, pred):
    """True if funding[i-count+1 .. i] all satisfy pred, 8h apart, no gaps."""
    if i - count + 1 < 0:
        return False
    for k in range(i - count + 1, i + 1):
        if not pred(funding[k][1]):
            return False
        if k > i - count + 1 and funding[k][0] - funding[k - 1][0] != 8 * HOUR:
            return False
    return True


def find_fires(funding):
    """Return {rule_name: [signal_ts, ...]} with first-completion counting."""
    fires = {
        "base (every 8h)": [],
        "capitulation cross": [],
        "deep negative <-0.01%": [],
        "above baseline 8h": [],
        "above baseline 24h": [],
        "above baseline 48h": [],
    }
    for i, (ts, rate) in enumerate(funding):
        fires["base (every 8h)"].append(ts)
        # (b) >=3 negative periods immediately before a >=0 period.
        if rate >= 0 and i >= 3:
            run = 0
            k = i - 1
            while k >= 0 and funding[k][1] < 0:
                if k < i - 1 and funding[k + 1][0] - funding[k][0] != 8 * HOUR:
                    break
                run += 1
                k -= 1
            if run >= 3 and funding[i][0] - funding[i - 1][0] == 8 * HOUR:
                fires["capitulation cross"].append(ts)
        # (c) first period of a deeply-negative run.
        if rate < -0.0001:
            prev_ok = (
                i == 0
                or funding[i - 1][1] >= -0.0001
                or ts - funding[i - 1][0] != 8 * HOUR
            )
            if prev_ok:
                fires["deep negative <-0.01%"].append(ts)
        # (d) streak completes exactly at 1 / 3 / 6 periods above baseline.
        for label, need in (("above baseline 8h", 1),
                            ("above baseline 24h", 3),
                            ("above baseline 48h", 6)):
            if consecutive(funding, i, need, lambda r: r > 0.0001) and not (
                i + 1 > need
                and consecutive(funding, i - 1, need, lambda r: r > 0.0001)
                and ts - funding[i - 1][0] == 8 * HOUR
            ):
                # For need==1 the "not already true" check above means:
                # previous period was not itself above baseline.
                fires[label].append(ts)
    return fires


def score(fires_ts, prices, split=None):
    """Win rates / median for one rule, optionally one split only."""
    horizons = (72, 24 * 7, 24 * 30)
    wins = {h: 0 for h in horizons}
    ns = {h: 0 for h in horizons}
    rets30 = []
    total = 0
    for ts in fires_ts:
        if split == "main" and ts >= SPLIT_TS:
            continue
        if split == "holdout" and ts < SPLIT_TS:
            continue
        total += 1
        i = prices.entry_index(ts)
        if i is None:
            continue
        for h in horizons:
            r = prices.forward_return(i, h)
            if r is not None:
                ns[h] += 1
                wins[h] += r > 0
                if h == 24 * 30:
                    rets30.append(r)
    def pct(h):
        return f"{100 * wins[h] / ns[h]:.1f}%" if ns[h] else "n/a"
    med = f"{100 * statistics.median(rets30):+.2f}%" if rets30 else "n/a"
    return total, ns[24 * 30], pct(72), pct(24 * 7), pct(24 * 30), med


def new_low_first(fires_ts, prices):
    """(e) Lower low within 28d after entry + median adverse excursion."""
    out = {}
    for split in (None, "main", "holdout"):
        n = below_close = below_low = 0
        maes = []
        for ts in fires_ts:
            if split == "main" and ts >= SPLIT_TS:
                continue
            if split == "holdout" and ts < SPLIT_TS:
                continue
            i = prices.entry_index(ts)
            if i is None:
                continue
            # Require the whole 28d window to be in the past; hours
            # missing from exchange outages are absent from the minimum.
            end = prices.ts[i] + 672 * HOUR
            if prices.ts[-1] < end:
                continue
            j = bisect.bisect_right(prices.ts, end)
            window_low = min(prices.low[i + 1:j])
            n += 1
            below_close += window_low < prices.close[i]
            below_low += window_low < prices.low[i]
            maes.append(window_low / prices.close[i] - 1.0)
        out[split or "all"] = (n, below_close, below_low, maes)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--cache-dir", default="~/.cache/btc-dip-backtests")
    ap.add_argument("--refresh", action="store_true",
                    help="re-download instead of using the cache")
    args = ap.parse_args()
    cache_dir = Path(args.cache_dir).expanduser()
    cache_dir.mkdir(parents=True, exist_ok=True)

    funding = load_funding(cache_dir, args.refresh)
    candles = load_binance_hourly(cache_dir, args.refresh)
    prices = PriceSeries(candles)
    fmt = lambda ts: datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d")
    print("Binance BTCUSDT perp funding capitulation test")
    print(f"funding periods: {len(funding)}  {fmt(funding[0][0])} .. {fmt(funding[-1][0])}")
    print(f"spot hourly candles: {len(candles)}  {fmt(candles[0][0])} .. {fmt(candles[-1][0])}")
    print("entry = spot close of hour at/after signal; win = forward return > 0;")
    print("main = signal < 2023-01-01, holdout = >= 2023-01-01\n")

    fires = find_fires(funding)
    header = (f"{'rule':<24} {'split':<8} {'fires':>6} {'n(+30d)':>8} "
              f"{'win+72h':>8} {'win+7d':>8} {'win+30d':>8} {'med+30d':>8}")
    print(header)
    print("-" * len(header))
    for rule, ts_list in fires.items():
        for split in (None, "main", "holdout"):
            total, n30, w72, w7, w30, med = score(ts_list, prices, split)
            print(f"{rule:<24} {split or 'all':<8} {total:>6} {n30:>8} "
                  f"{w72:>8} {w7:>8} {w30:>8} {med:>8}")
        print()

    print("Capitulation cross: new low within 28d after entry "
          "(28d window fully in the past)")
    for split, (n, bc, bl, maes) in new_low_first(
            fires["capitulation cross"], prices).items():
        if n:
            print(f"  {split:<8} n={n:<5} below entry-hour low: "
                  f"{bl}/{n} = {100 * bl / n:.1f}%   "
                  f"below entry close: {bc}/{n} = {100 * bc / n:.1f}%   "
                  f"median max adverse excursion: "
                  f"{100 * statistics.median(maes):.1f}%")


if __name__ == "__main__":
    main()
