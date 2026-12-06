"""Shared data loading for btc-dip-backtests. Stdlib only, no API keys.

Price sources (keyless):
- Binance spot BTCUSDT daily klines (data-api.binance.vision), from 2017-08.
- Bitstamp BTC/USD daily OHLC (bitstamp.net public API), from 2014-09.
All days are UTC. Weeks are Sat-Fri built from daily bars.
"""
import datetime
import json
import os
import urllib.request

UA = {"User-Agent": "btc-dip-backtests/1.0"}
CACHE = os.path.expanduser("~/.cache/btc-dip-backtests")


def _get_json(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def _cached(name, loader, ttl_hours=24):
    """Cache with TTL: refetch when older than ttl_hours so reruns do not
    silently reuse frozen data (audit Dec 7 2026). On fetch failure fall
    back to the stale cache rather than crashing."""
    import time
    os.makedirs(CACHE, exist_ok=True)
    path = os.path.join(CACHE, name)
    fresh = (os.path.exists(path)
             and time.time() - os.path.getmtime(path) < ttl_hours * 3600)
    if fresh:
        with open(path) as f:
            return json.load(f)
    try:
        data = loader()
    except Exception:
        if os.path.exists(path):
            with open(path) as f:
                return json.load(f)
        raise
    with open(path, "w") as f:
        json.dump(data, f)
    return data


def binance_daily():
    """Return list of (date, high, low, close) for BTCUSDT spot, UTC days."""
    def load():
        rows, start = [], 1501545600000  # 2017-08-01
        while True:
            batch = _get_json(
                "https://data-api.binance.vision/api/v3/klines"
                f"?symbol=BTCUSDT&interval=1d&limit=1000&startTime={start}")
            if not batch:
                break
            rows += batch
            start = batch[-1][0] + 86400000
            if len(batch) < 1000:
                break
        return rows
    rows = _cached("binance_daily.json", load)
    return [(datetime.datetime.fromtimestamp(r[0] / 1000, datetime.timezone.utc).date(),
             float(r[2]), float(r[3]), float(r[4])) for r in rows]


def bitstamp_daily():
    """Return list of (date, high, low, close) for BTC/USD, UTC days, from 2014."""
    def load():
        rows, start = [], 1410912000  # 2014-09-17
        while True:
            d = _get_json("https://www.bitstamp.net/api/v2/ohlc/btcusd/"
                          f"?step=86400&limit=1000&start={start}")
            batch = d["data"]["ohlc"]
            if not batch:
                break
            rows += batch
            start = int(batch[-1]["timestamp"]) + 86400
            if len(batch) < 1000:
                break
        return rows
    rows = _cached("bitstamp_daily.json", load)
    out, seen = [], set()
    for r in rows:
        date = datetime.datetime.fromtimestamp(int(r["timestamp"]),
                                               datetime.timezone.utc).date()
        if date in seen:
            continue
        seen.add(date)
        out.append((date, float(r["high"]), float(r["low"]), float(r["close"])))
    return sorted(out)


def gate_flags(days):
    """Knife gate per day: close <= -10% from trailing 364d max close, OR
    close below a falling 210-day MA (30-week MA analogue; slope vs 70d ago).
    Trailing data only."""
    closes = [d[3] for d in days]
    gate = []
    for i, c in enumerate(closes):
        mx = max(closes[max(0, i - 363):i + 1])
        g = c / mx - 1 <= -0.10
        if i >= 280:
            ma = sum(closes[i - 209:i + 1]) / 210
            ma_old = sum(closes[i - 279:i - 69]) / 210
            g = g or (c < ma and ma < ma_old)
        gate.append(g)
    return gate


def weekly_bars(days):
    """Sat-Fri weeks from daily bars. Incomplete final week excluded.
    Each bar: dict(fri, i, hi, lo, close, loc, gate, run).
    loc = (close-lo)/(hi-lo); run = consecutive knife weeks ending here."""
    gate = gate_flags(days)
    weeks = {}
    for i, (d, h, l, c) in enumerate(days):
        fri = d + datetime.timedelta(days=(4 - d.weekday()) % 7)
        weeks.setdefault(fri, []).append(i)
    wk = []
    for fri in sorted(weeks):
        idx = weeks[fri]
        if days[idx[-1]][0] != fri:
            continue
        hi = max(days[i][1] for i in idx)
        lo = min(days[i][2] for i in idx)
        close = days[idx[-1]][3]
        loc = (close - lo) / (hi - lo) if hi > lo else 0.5
        wk.append(dict(fri=fri, i=idx[-1], hi=hi, lo=lo, close=close,
                       loc=loc, gate=gate[idx[-1]]))
    run = 0
    for w in wk:
        run = run + 1 if (w["gate"] and w["loc"] < 0.33) else 0
        w["run"] = run
    return wk
