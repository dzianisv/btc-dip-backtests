#!/usr/bin/env python3
"""Daily-candle turn detection vs the weekly interest-returned signal.

Question: the weekly close is slow (by Friday the bounce may be +10%).
Can daily candles call the turn earlier without confidence collapsing?

Context (knife gate, same as knife.py): close <= -10% from trailing 364d
max close OR close below a falling 210d MA. Deep variant: drawdown <= -30%.
All rules require the gate on the signal day.

Rules (signal day i, entry at close[i]):
  1 loc67_after_knife_day  loc>0.67, first such day, with >=1 loc<0.33
                           gate day in the prior 14 days
  2 loc67_2d / loc67_3d    loc>0.67 for 2 / 3 consecutive days (first
                           completion of the run)
  3 two_green              2 green closes in a row, new 28d low within
                           the prior 7 days (incl. signal day)
  4 close_above_prev_high  close > prior day high, new 28d low within 7d
  5 engulfing              bullish engulfing day
  6 loc67_above_ma7        loc>0.67 and close above 7d MA
    ma20_reclaim           close crosses above 20d MA
  7 loc80                  loc>0.8 single day
  8 higher_low_close_2d    low and close both higher than prior day,
                           2 days in a row

Outcome O1 (same as weekly interest): no low below signal-day low in the
next 28 days AND close higher at +30d. Dedup: first fire, then skip 28d.
Missed growth: entry vs lowest close of prior 28d. Adverse: min close of
next 28d vs entry. Comparators: weekly interest-returned (interest.py:
72.7% 8/11 Binance, missed +10.4%) and buying the knife week close.

Usage: python3 scripts/daily_turn.py
"""
import datetime
import json
import os
import statistics as st
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import CACHE, gate_flags, weekly_bars, _get_json


def _cache_fresh(path, ttl_hours=24):
    import time
    return (os.path.exists(path)
            and time.time() - os.path.getmtime(path) < ttl_hours * 3600)


def load_ohlc(source):
    """(date, open, high, low, close) list; raw cache keeps the open."""
    if source == "binance":
        path = os.path.join(CACHE, "binance_daily.json")
        if not _cache_fresh(path):
            rows, start = [], 1501545600000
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
            os.makedirs(CACHE, exist_ok=True)
            json.dump(rows, open(path, "w"))
        rows = json.load(open(path))
        out = [(datetime.datetime.fromtimestamp(
                    r[0] / 1000, datetime.timezone.utc).date(),
                float(r[1]), float(r[2]), float(r[3]), float(r[4]))
               for r in rows]
    else:
        path = os.path.join(CACHE, "bitstamp_daily.json")
        if not _cache_fresh(path):
            rows, start = [], 1410912000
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
            os.makedirs(CACHE, exist_ok=True)
            json.dump(rows, open(path, "w"))
        rows = json.load(open(path))
        out, seen = [], set()
        for r in rows:
            date = datetime.datetime.fromtimestamp(
                int(r["timestamp"]), datetime.timezone.utc).date()
            if date in seen:
                continue
            seen.add(date)
            out.append((date, float(r["open"]), float(r["high"]),
                        float(r["low"]), float(r["close"])))
        out.sort()
    # drop the possibly incomplete final day
    if out and out[-1][0] >= datetime.datetime.now(
            datetime.timezone.utc).date():
        out = out[:-1]
    return out


def evaluate(days, fires):
    """fires: signal indices. Returns stats dict (dedup 28d)."""
    closes = [d[4] for d in days]
    lows = [d[3] for d in days]
    raw = [i for i in fires if i + 30 < len(days)]
    sig, last = [], -10 ** 9
    for i in raw:
        if i - last > 28:
            sig.append(i)
            last = i

    def stats(idxs):
        if not idxs:
            return None
        wins = sum(1 for i in idxs
                   if min(lows[i + 1:i + 29]) >= lows[i]
                   and closes[i + 30] > closes[i])
        # alt: reference low = lowest low of prior 28d (episode low),
        # the daily analogue of the weekly signal-week low
        wins_alt = sum(1 for i in idxs
                       if min(lows[i + 1:i + 29])
                       >= min(lows[max(0, i - 27):i + 1])
                       and closes[i + 30] > closes[i])
        r30 = [closes[i + 30] / closes[i] - 1 for i in idxs]
        r90 = [closes[i + 90] / closes[i] - 1 for i in idxs
               if i + 90 < len(days)]
        missed = [closes[i] / min(closes[max(0, i - 27):i + 1]) - 1
                  for i in idxs]
        adverse = [min(closes[i + 1:i + 29]) / closes[i] - 1 for i in idxs]
        return dict(n=len(idxs), wins=wins, conf=wins / len(idxs),
                    wins_alt=wins_alt, conf_alt=wins_alt / len(idxs),
                    med30=st.median(r30),
                    med90=st.median(r90) if r90 else None,
                    missed=st.median(missed), adverse=st.median(adverse))

    pre = [i for i in sig if days[i][0].year < 2023]
    post = [i for i in sig if days[i][0].year >= 2023]
    return dict(raw=len(raw), all=stats(sig), pre=stats(pre),
                post=stats(post), dates=[days[i][0] for i in sig])


def rules(days, gate):
    o = [d[1] for d in days]
    h = [d[2] for d in days]
    lo = [d[3] for d in days]
    c = [d[4] for d in days]
    loc = [(c[i] - lo[i]) / (h[i] - lo[i]) if h[i] > lo[i] else 0.5
           for i in range(len(days))]

    def new_low_28(i):
        return lo[i] <= min(lo[max(0, i - 27):i + 1])

    def recent_new_low(i):
        return any(new_low_28(j) for j in range(max(0, i - 7), i + 1))

    def ma(i, n):
        return sum(c[i - n + 1:i + 1]) / n if i >= n - 1 else None

    out = {k: [] for k in
           ["loc67_after_knife_day", "loc67_2d", "loc67_3d", "two_green",
            "close_above_prev_high", "engulfing", "loc67_above_ma7",
            "ma20_reclaim", "loc80", "higher_low_close_2d"]}
    for i in range(30, len(days)):
        if not gate[i]:
            continue
        if (loc[i] > 0.67 and loc[i - 1] <= 0.67 and any(
                loc[j] < 0.33 and gate[j]
                for j in range(max(0, i - 14), i))):
            out["loc67_after_knife_day"].append(i)
        if loc[i] > 0.67 and loc[i - 1] > 0.67 and loc[i - 2] <= 0.67:
            out["loc67_2d"].append(i)
        if (loc[i] > 0.67 and loc[i - 1] > 0.67 and loc[i - 2] > 0.67
                and loc[i - 3] <= 0.67):
            out["loc67_3d"].append(i)
        if c[i] > o[i] and c[i - 1] > o[i - 1] and recent_new_low(i):
            out["two_green"].append(i)
        if c[i] > h[i - 1] and recent_new_low(i):
            out["close_above_prev_high"].append(i)
        if (c[i] > o[i] and c[i - 1] < o[i - 1]
                and c[i] >= o[i - 1] and o[i] <= c[i - 1]):
            out["engulfing"].append(i)
        if loc[i] > 0.67 and ma(i, 7) and c[i] > ma(i, 7):
            out["loc67_above_ma7"].append(i)
        if ma(i, 20) and ma(i - 1, 20) and c[i] > ma(i, 20) \
                and c[i - 1] <= ma(i - 1, 20):
            out["ma20_reclaim"].append(i)
        if loc[i] > 0.8:
            out["loc80"].append(i)
        if (lo[i] > lo[i - 1] and c[i] > c[i - 1]
                and lo[i - 1] > lo[i - 2] and c[i - 1] > c[i - 2]):
            out["higher_low_close_2d"].append(i)
    return out



def zone_flags(days):
    """Value zone >=2/4 per day (same checks as interest.py)."""
    from interest import coinmetrics, bitview_supply_in_profit
    cm, iss = {}, []
    for row in coinmetrics():
        date = datetime.date.fromisoformat(row["time"][:10])
        try:
            mvrv = float(row["CapMVRVCur"])
            mcap = float(row["CapMrktCurUSD"])
            sply = float(row["SplyCur"])
            iu = float(row["IssTotUSD"])
        except (KeyError, TypeError, ValueError):
            continue
        iss.append((date, iu))
        cm[date] = dict(mvrv=mvrv, sply=sply,
                        realized=(mcap / mvrv) / sply)
    iss.sort()
    iv = [v for _, v in iss]
    puell = {}
    for i, (d, _) in enumerate(iss):
        if i >= 364:
            puell[d] = iv[i] / (sum(iv[i - 364:i + 1]) / 365)
    sip = bitview_supply_in_profit()

    def asof(t, date):
        for _ in range(10):
            if date in t:
                return t[date]
            date -= datetime.timedelta(days=1)
        return None

    out = []
    for d in days:
        row, p, s = asof(cm, d[0]), asof(puell, d[0]), asof(sip, d[0])
        checks = []
        if row:
            checks += [row["mvrv"] < 1.0, d[4] <= 1.10 * row["realized"]]
        if p is not None:
            checks.append(p < 0.5)
        if s is not None and row:
            checks.append(s / row["sply"] < 0.55)
        out.append(len(checks) >= 2 and sum(checks) >= 2)
    return out


def fmt(s):
    if not s:
        return "n=0"
    med90 = f"{s['med90']:+.1%}" if s["med90"] is not None else "n/d"
    return (f"{s['conf']:.1%} ({s['wins']}/{s['n']}) | "
            f"{s['conf_alt']:.1%} ({s['wins_alt']}/{s['n']}) | {s['n']} | "
            f"{s['med30']:+.1%} | {med90} | {s['missed']:+.1%} | "
            f"{s['adverse']:+.1%}")


def main():
    for source in ["binance", "bitstamp"]:
        days = load_ohlc(source)
        closes = [d[4] for d in days]
        gate = gate_flags([(d[0], d[2], d[3], d[4]) for d in days])
        deep = []
        for i, cl in enumerate(closes):
            mx = max(closes[max(0, i - 363):i + 1])
            deep.append(cl / mx - 1 <= -0.30)
        print(f"\n## {source} {days[0][0]}..{days[-1][0]}")
        for name, g in [("gate -10%", gate), ("deep -30%", deep)]:
            print(f"\n### {name}")
            print("| rule | conf O1 day-low | conf alt episode-low | n | med +30d | med +90d | "
                  "missed | adverse | raw | pre-2023 | 2023+ |")
            print("|---|---|---|---:|---:|---:|---:|---:|---:|---|---|")
            for rule, fires in rules(days, g).items():
                ev = evaluate(days, fires)
                pre = (f"{ev['pre']['conf']:.1%} ({ev['pre']['wins']}/"
                       f"{ev['pre']['n']})" if ev["pre"] else "n=0")
                post = (f"{ev['post']['conf']:.1%} ({ev['post']['wins']}/"
                        f"{ev['post']['n']})" if ev["post"] else "n=0")
                print(f"| {rule} | {fmt(ev['all'])} | {ev['raw']} | "
                      f"{pre} | {post} |")
        # zone-filtered daily variants (gate -10%)
        zone = zone_flags(days)
        print("\nzone-filtered daily (gate -10%):")
        for k, fires in rules(days, gate).items():
            ev = evaluate(days, [i for i in fires if zone[i]])
            print(f"{k} +zone: {fmt(ev['all'])} raw={ev['raw']}")
        # comparator: weekly loc>0.67 in gate, no value zone
        wk0 = weekly_bars([(d[0], d[2], d[3], d[4]) for d in days])
        fires, inrun = [], False
        for w in wk0:
            q = w["loc"] > 0.67 and w["gate"]
            if q and not inrun:
                fires.append(w["i"])
            inrun = q
        ev = evaluate(days, fires)
        print(f"comparator weekly loc67 gate NO zone: {fmt(ev['all'])} "
              f"raw={ev['raw']}")
        # comparator: buying the knife week close (first of run)
        wk = weekly_bars([(d[0], d[2], d[3], d[4]) for d in days])
        knife_fires = [w["i"] for w in wk if w["run"] == 1]
        ev = evaluate(days, knife_fires)
        print(f"\ncomparator knife week close buy: {fmt(ev['all'])} "
              f"raw={ev['raw']}")
        print("comparator weekly interest-returned (interest.py): "
              "72.7% (8/11) Binance / 60.9% (14/23) Bitstamp, "
              "missed +10.4%, med +90d +44.9% (Binance)")


if __name__ == "__main__":
    main()
