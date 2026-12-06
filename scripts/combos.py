#!/usr/bin/env python3
"""Signal combinations: volume + RSI, volume + daily top-third, triples.

Question (user, Dec 7 2026): "What if get volume and rsi or volume and
third 1/3 top" -- components alone are coin flips (volume spike strict
72h reversal 42.7%, daily top-third current-conditions 40.4%, RSI<30
51.4% higher in 30d). Do combinations clear 60% with n>=20?

Context: knife gate (close <= -10% from trailing 364d max close OR close
below falling 210d MA), evaluated on the last completed day for hourly
signals, on the signal day for daily-close signals. Entry at signal
close. No lookahead: same-day daily loc / zone combos enter at that
day's close; volume+funding enters at the later of the two events.

Data: Binance hourly+daily 2017-2026; Coinbase premium and Binance perp
funding from 2020 (cache/API start), so those combos cover 2020-2026.

Outcome (uniform): confidence = no hourly low below episode low (lowest
daily low of prior 28 completed days and signal-hour low) in next 28d
AND close higher at +30d. Strict 72h reversal also printed: no low
below entry-hour low in next 72h AND +72h close above entry.
Dedup: first fire, next >28d later; raw count shown.
Missed: entry vs lowest daily close of prior 28 completed days.
Adverse: min hourly close of next 28d vs entry. Holdout: 2023+.

Usage: python3 scripts/combos.py
"""
import bisect
import datetime
import os
import statistics as st
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import CACHE, gate_flags
from daily_turn import load_ohlc, zone_flags
from premium_volume import load_binance_hourly, load_coinbase_hourly
from rsi_macd import rsi_series
from funding import load_funding, find_fires as funding_fires

HOUR = 3600
DAY = 86400


def main():
    cache = Path(CACHE)
    start_ts = int(datetime.datetime(2017, 8, 1,
                                     tzinfo=datetime.timezone.utc).timestamp())
    # read caches directly: loaders fetch the missing tail and Binance
    # 418-rate-limits that; cached series end at last completed fetch
    import csv as _csv
    hourly = []
    with open(cache / "binance_btcusdt_1h.csv") as f:
        for r in _csv.DictReader(f):
            hourly.append((int(r["open_time_ms"]) // 1000, float(r["open"]),
                           float(r["high"]), float(r["low"]),
                           float(r["close"]), float(r["volume"]),
                           float(r["taker_buy_volume"])))
    coinbase = {}
    with open(cache / "coinbase_btcusd_1h.csv") as f:
        for r in _csv.DictReader(f):
            coinbase[int(r["time_s"])] = float(r["close"])
    days = load_ohlc("binance")
    dates = [d[0] for d in days]
    didx = {d: i for i, d in enumerate(dates)}
    closes = [d[4] for d in days]
    lows = [d[3] for d in days]
    loc = [(d[4] - d[3]) / (d[2] - d[3]) if d[2] > d[3] else 0.5
           for d in days]
    gate = gate_flags([(d[0], d[2], d[3], d[4]) for d in days])
    rsi = rsi_series(closes)
    zone = zone_flags(days)

    hts = [r[0] for r in hourly]
    hidx = {r[0]: i for i, r in enumerate(hourly)}
    hlow = [r[3] for r in hourly]
    hclose = [r[4] for r in hourly]

    def day_of(ts):
        return datetime.datetime.fromtimestamp(
            ts, datetime.timezone.utc).date()

    def gate_prior_day(ts):
        i = didx.get(day_of(ts) - datetime.timedelta(days=1))
        return bool(i is not None and gate[i])

    # volume spike hours: taker-buy > 2x mean of previous 24h, up close,
    # consecutive hours required; first-completion events
    spike = [False] * len(hourly)
    for i in range(24, len(hourly)):
        if hts[i] - hts[i - 24] != 24 * HOUR:
            continue
        prev_mean = sum(hourly[j][6] for j in range(i - 24, i)) / 24
        spike[i] = hourly[i][6] > 2 * prev_mean and hourly[i][4] > hourly[i][1]
    spike_events = [i for i in range(len(hourly)) if spike[i]
                    and not (i > 0 and spike[i - 1]
                             and hts[i] - hts[i - 1] == HOUR)
                    and gate_prior_day(hts[i])]
    spike2_events = [i for i in range(1, len(hourly))
                     if spike[i] and spike[i - 1]
                     and hts[i] - hts[i - 1] == HOUR
                     and not (i > 1 and spike[i - 2]
                              and hts[i - 1] - hts[i - 2] == HOUR)
                     and gate_prior_day(hts[i])]

    def rsi_prior_day(ts):
        i = didx.get(day_of(ts) - datetime.timedelta(days=1))
        return rsi[i] if i is not None else None

    def day_close_ts(i):
        """Hourly index of last hour of daily bar i (23:00 UTC)."""
        ts = int(datetime.datetime.combine(
            dates[i], datetime.time(23),
            tzinfo=datetime.timezone.utc).timestamp())
        return hidx.get(ts)

    rules = {}

    def add(name, idxs):
        rules[name] = sorted({i for i in idxs if i is not None})

    # components alone (same framework)
    add("volume alone", spike_events)
    add("daily loc>0.67 gate",
        [day_close_ts(i) for i in range(30, len(days))
         if gate[i] and loc[i] > 0.67 and loc[i - 1] <= 0.67])
    add("RSI<30 first day gate",
        [day_close_ts(i) for i in range(30, len(days))
         if gate[i] and rsi[i] is not None and rsi[i] < 30
         and (rsi[i - 1] is None or rsi[i - 1] >= 30)])

    # 1. volume + RSI (prior completed day)
    for name, pred in [("volume + RSI<30", lambda r: r < 30),
                       ("volume + RSI<35", lambda r: r < 35),
                       ("volume + RSI>50", lambda r: r > 50)]:
        add(name, [i for i in spike_events
                   if (r := rsi_prior_day(hts[i])) is not None and pred(r)])

    # 2. volume + daily top-third
    def spike_day_loc(i):
        d = didx.get(day_of(hts[i]))
        return loc[d] if d is not None else None

    add("volume + same-day loc>0.67 (entry day close)",
        [day_close_ts(didx[day_of(hts[i])]) for i in spike_events
         if spike_day_loc(i) is not None and spike_day_loc(i) > 0.67])
    add("volume, next-day loc>0.67 (entry next day close)",
        [day_close_ts(didx[day_of(hts[i])] + 1) for i in spike_events
         if didx.get(day_of(hts[i])) is not None
         and didx[day_of(hts[i])] + 1 < len(days)
         and loc[didx[day_of(hts[i])] + 1] > 0.67
         and gate[didx[day_of(hts[i])] + 1]])

    # 3. daily loc>0.67 + RSI variants (RSI at signal day close)
    base = [i for i in range(30, len(days))
            if gate[i] and loc[i] > 0.67 and loc[i - 1] <= 0.67]
    add("loc>0.67 + RSI<35",
        [day_close_ts(i) for i in base
         if rsi[i] is not None and rsi[i] < 35])
    add("loc>0.67 + RSI crosses up 30",
        [day_close_ts(i) for i in base
         if rsi[i] is not None and rsi[i - 1] is not None
         and rsi[i - 1] < 30 <= rsi[i]])
    add("loc>0.67 + RSI>50",
        [day_close_ts(i) for i in base
         if rsi[i] is not None and rsi[i] > 50])

    # 4. volume 2h + loc; volume + premium; volume + funding cross
    add("volume 2h + same-day loc>0.67",
        [day_close_ts(didx[day_of(hts[i])]) for i in spike2_events
         if spike_day_loc(i) is not None and spike_day_loc(i) > 0.67])
    add("volume + premium>0 same hour",
        [i for i in spike_events
         if hts[i] in coinbase and coinbase[hts[i]] > hclose[i]])
    crosses = funding_fires(load_funding(cache))["capitulation cross"]
    combo = []
    for i in spike_events:
        near = [c for c in crosses if abs(c - hts[i]) <= 48 * HOUR]
        if near:
            entry_ts = max(hts[i], min(near, key=lambda c: abs(c - hts[i])))
            # entry at first hourly close at/after entry_ts
            j = bisect.bisect_left(hts, entry_ts)
            if j < len(hourly):
                combo.append(j)
    add("volume + funding cross within 48h", combo)

    # 5. triple
    add("volume + loc>0.67 + zone>=2/4",
        [day_close_ts(didx[day_of(hts[i])]) for i in spike_events
         if spike_day_loc(i) is not None and spike_day_loc(i) > 0.67
         and zone[didx[day_of(hts[i])]]])

    def evaluate(idxs):
        idxs = [i for i in idxs if i is not None
                and hts[i] + 30 * DAY <= hts[-1]]
        raw = len(idxs)
        sig, last = [], -10 ** 18
        for i in idxs:
            if hts[i] - last > 28 * DAY:
                sig.append(i)
                last = hts[i]

        def stats(sel):
            if not sel:
                return None
            wins = strict = 0
            r30, r90, missed, adverse = [], [], [], []
            for i in sel:
                d = didx.get(day_of(hts[i]))
                ep_low = min(min(lows[max(0, d - 28):d]) if d else 1e18,
                             hlow[i])
                end28 = bisect.bisect_right(hts, hts[i] + 28 * DAY)
                k30 = bisect.bisect_left(hts, hts[i] + 30 * DAY)
                if min(hlow[i + 1:end28]) >= ep_low \
                        and hclose[k30] > hclose[i]:
                    wins += 1
                end72 = bisect.bisect_right(hts, hts[i] + 72 * HOUR)
                k72 = bisect.bisect_left(hts, hts[i] + 72 * HOUR)
                if k72 < len(hourly) and min(hlow[i + 1:end72]) >= hlow[i] \
                        and hclose[k72] > hclose[i]:
                    strict += 1
                r30.append(hclose[k30] / hclose[i] - 1)
                k90 = bisect.bisect_left(hts, hts[i] + 90 * DAY)
                if k90 < len(hourly):
                    r90.append(hclose[k90] / hclose[i] - 1)
                if d:
                    missed.append(hclose[i]
                                  / min(closes[max(0, d - 28):d]) - 1)
                adverse.append(min(hclose[i + 1:end28]) / hclose[i] - 1)
            return dict(n=len(sel), wins=wins, conf=wins / len(sel),
                        strict=strict, med30=st.median(r30),
                        med90=st.median(r90) if r90 else None,
                        missed=st.median(missed) if missed else None,
                        adverse=st.median(adverse))

        pre = [i for i in sig if day_of(hts[i]).year < 2023]
        post = [i for i in sig if day_of(hts[i]).year >= 2023]
        return raw, stats(sig), stats(pre), stats(post)

    print(f"Binance hourly {day_of(hts[0])}..{day_of(hts[-1])}, "
          f"daily {dates[0]}..{dates[-1]}, knife gate, dedup 28d")
    print("premium/funding combos cover 2020-2026 only")
    print("| rule | confidence | strict 72h | n | med +30d | med +90d | "
          "missed | adverse | raw | pre-2023 | 2023+ |")
    print("|---|---|---|---:|---:|---:|---:|---:|---:|---|---|")
    for name, idxs in rules.items():
        raw, s, pre, post = evaluate(idxs)
        if not s:
            print(f"| {name} | n=0 | | 0 | | | | | {raw} | | |")
            continue

        def cf(x):
            return f"{x['conf']:.1%} ({x['wins']}/{x['n']})" if x else "n=0"

        def pc(x):
            return f"{x:+.1%}" if x is not None else "n/d"

        print(f"| {name} | {cf(s)} | {s['strict'] / s['n']:.1%} "
              f"({s['strict']}/{s['n']}) | {s['n']} | {pc(s['med30'])} | "
              f"{pc(s['med90'])} | {pc(s['missed'])} | {pc(s['adverse'])} | "
              f"{raw} | {cf(pre)} | {cf(post)} |")
    print("components published: volume strict 42.7% (994/2328) all hours "
          "no gate; daily top-third current-conditions 40.4% (23/57); "
          "RSI<30 higher +30d 51.4% (18/35)")


if __name__ == "__main__":
    main()
