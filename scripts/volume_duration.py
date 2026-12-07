#!/usr/bin/env python3
"""Volume duration: how many hours must buying volume stay elevated?

Question (user, Dec 7 2026): the Dec 6 bounce volume was elevated for
only one hour -- from the backtest, how many hours of elevated volume
give good confidence?

Published anchors (premium_volume.py, Coinbase-aligned hours, 2020+):
1h spike strict-72h reversal 42.7% (994/2328), 2 consecutive hours
47.8% (221/462). This script extends the duration curve to
every hour 1-24, plus 32/48/60/72, under three elevated definitions:

  run >2x / >1.5x: each hour's Binance taker-buy volume exceeds
    2x (or 1.5x) the mean of the previous 24 hours AND the hour
    closes up (the live rule at 2x). Note baseline contamination:
    as a run continues, spike hours enter the previous-24h mean and
    raise the bar, so long runs are mechanically near-impossible
    (max >2x run in the sample is 6h, once; 8h+ never happens).
  cumulative W h >2x / >1.5x expected: sum of taker-buy over the
    last W hours exceeds 2x (or 1.5x) W times the mean hourly
    taker-buy of the 24 hours BEFORE the window (baseline not
    contaminated), and the window closes net up. W = 1-24, 32/48/60/72.

Contexts:
  A) Knife gate (primary, same as combos.py): gate = daily close
     <= -10% from trailing 364d max close OR below falling 210d MA,
     evaluated on the last completed day before the signal hour.
     First-completion counting, dedup 28d (first fire, next >28d).
  B) All hours 2020+, first-completion only, Binance hours only
     (published 42.7/47.8 used Coinbase-aligned hours; Binance-only
     gives 43.1/47.9 -- same curve, alignment is not the story).

Outcomes (uniform): strict72 = no hourly low below the min low of
the prior 72h in the next 72h AND +72h close above entry (strict
rev B of premium_volume.py, the published definition); conf28 = no
hourly low below the episode low (lowest daily low of prior 28
completed days and signal-hour low) in next 28d AND close higher at
+30d (combos.py definition). Entry at signal-hour close. Missed =
entry vs lowest daily close of prior 28 completed days. Adverse =
min hourly close of next 28d vs entry. Holdout = 2023+.
Only fires with +30d of data are scored.

Verdict bar (user): good confidence = >=60% with n>=20 and
holdout >=55%. No live threshold change follows from this script.

Usage: python3 scripts/volume_duration.py
"""
import bisect
import csv
import datetime
import os
import statistics as st
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import CACHE, gate_flags
from daily_turn import load_ohlc

HOUR = 3600
DAY = 86400
DURATIONS = tuple(range(1, 25)) + (32, 48, 60, 72)
WINDOWS = tuple(range(1, 25)) + (32, 48, 60, 72)


def main():
    cache = Path(CACHE)
    # read cache directly, as combos.py: loaders fetch the missing tail
    # and Binance rate-limits that; cached series end at last fetch
    hourly = []
    with open(cache / "binance_btcusdt_1h.csv") as f:
        for r in csv.DictReader(f):
            hourly.append((int(r["open_time_ms"]) // 1000, float(r["open"]),
                           float(r["high"]), float(r["low"]),
                           float(r["close"]),
                           float(r["taker_buy_volume"])))
    days = load_ohlc("binance")
    dates = [d[0] for d in days]
    didx = {d: i for i, d in enumerate(dates)}
    closes = [d[4] for d in days]
    lows = [d[3] for d in days]
    gate = gate_flags([(d[0], d[2], d[3], d[4]) for d in days])

    hts = [r[0] for r in hourly]
    hlow = [r[3] for r in hourly]
    hclose = [r[4] for r in hourly]
    tb = [r[5] for r in hourly]
    pref = [0.0]
    for x in tb:
        pref.append(pref[-1] + x)

    def day_of(ts):
        return datetime.datetime.fromtimestamp(
            ts, datetime.timezone.utc).date()

    def gate_prior_day(ts):
        i = didx.get(day_of(ts) - datetime.timedelta(days=1))
        return bool(i is not None and gate[i])

    def consecutive(i, count):
        return (i - count + 1 >= 0
                and hts[i] - hts[i - count + 1] == (count - 1) * HOUR)

    def run_lengths(mult):
        """Consecutive elevated hours ending at i (live rule shape)."""
        run = [0] * len(hourly)
        for i in range(24, len(hourly)):
            if not consecutive(i, 25):
                continue
            prev_mean = (pref[i] - pref[i - 24]) / 24
            if tb[i] > mult * prev_mean and hclose[i] > hourly[i][1]:
                run[i] = (run[i - 1] + 1
                          if hts[i] - hts[i - 1] == HOUR else 1)
        return run

    def cumulative_events(window, mult):
        """First hour the trailing window sum exceeds mult x expected."""
        events, prev = [], False
        for i in range(len(hourly)):
            cond = False
            start = i - window + 1
            if start - 24 >= 0 and consecutive(i, window + 24):
                baseline = (pref[start] - pref[start - 24]) / 24
                total = pref[i + 1] - pref[start]
                cond = (total > mult * window * baseline
                        and hclose[i] > hourly[start][1])
            if cond and not prev:
                events.append(i)
            prev = cond
        return events

    def evaluate(idxs, dedup=False, gate_req=False, start2020=False):
        idxs = [i for i in idxs
                if hts[i] + 30 * DAY <= hts[-1]
                and (not gate_req or gate_prior_day(hts[i]))
                and (not start2020 or hts[i] >= 1577836800)]
        raw = len(idxs)
        if dedup:
            sig, last = [], -10 ** 18
            for i in idxs:
                if hts[i] - last > 28 * DAY:
                    sig.append(i)
                    last = hts[i]
            idxs = sig

        def stats(sel):
            if not sel:
                return None
            sw = sn = cw = 0
            r72, r30, missed, adverse = [], [], [], []
            for i in sel:
                d = didx.get(day_of(hts[i]))
                ep_low = min(min(lows[max(0, d - 28):d]) if d else 1e18,
                             hlow[i])
                end28 = bisect.bisect_right(hts, hts[i] + 28 * DAY)
                k30 = bisect.bisect_left(hts, hts[i] + 30 * DAY)
                if min(hlow[i + 1:end28]) >= ep_low \
                        and hclose[k30] > hclose[i]:
                    cw += 1
                end72 = bisect.bisect_right(hts, hts[i] + 72 * HOUR)
                k72 = bisect.bisect_left(hts, hts[i] + 72 * HOUR)
                if k72 < len(hourly):
                    sn += 1
                    if min(hlow[i + 1:end72]) >= min(hlow[max(0, i - 71):i + 1]) \
                            and hclose[k72] > hclose[i]:
                        sw += 1
                    r72.append(hclose[k72] / hclose[i] - 1)
                r30.append(hclose[k30] / hclose[i] - 1)
                if d:
                    missed.append(hclose[i]
                                  / min(closes[max(0, d - 28):d]) - 1)
                adverse.append(min(hclose[i + 1:end28]) / hclose[i] - 1)
            return dict(n=len(sel), sw=sw, sn=sn, cw=cw,
                        med72=st.median(r72), med30=st.median(r30),
                        missed=st.median(missed),
                        adverse=st.median(adverse))

        pre = [i for i in idxs if day_of(hts[i]).year < 2023]
        post = [i for i in idxs if day_of(hts[i]).year >= 2023]
        return raw, stats(idxs), stats(pre), stats(post)

    def cf(x):
        return f"{x['cw'] / x['n']:.1%} ({x['cw']}/{x['n']})" if x else "n=0"

    def sf(x):
        return (f"{x['sw'] / x['sn']:.1%} ({x['sw']}/{x['sn']})"
                if x and x["sn"] else "n=0")

    def pc(x):
        return f"{x:+.1%}" if x is not None else "n/d"

    def panel(title, rows, **kw):
        print(f"\n{title}")
        print("| duration | strict72 | conf28 | n | med +72h | med +30d | "
              "missed | adverse | raw | holdout strict72 | holdout conf28 |")
        print("|---|---|---|---:|---:|---:|---:|---:|---:|---|---|")
        for label, idxs in rows:
            raw, s, _pre, post = evaluate(idxs, **kw)
            if not s:
                print(f"| {label} | n=0 | n=0 | 0 | | | | | {raw} | | |")
                continue
            print(f"| {label} | {sf(s)} | {cf(s)} | {s['n']} | "
                  f"{pc(s['med72'])} | {pc(s['med30'])} | {pc(s['missed'])} | "
                  f"{pc(s['adverse'])} | {raw} | {sf(post)} | {cf(post)} |")

    print(f"Binance hourly {day_of(hts[0])}..{day_of(hts[-1])}, "
          f"daily {dates[0]}..{dates[-1]}")
    print("strict72 = no new 72h low in next 72h + higher +72h close; "
          "conf28 = no new episode low in 28d + higher +30d close")

    runs = {mult: run_lengths(mult) for mult in (2.0, 1.5)}
    for mult in (2.0, 1.5):
        print(f"max consecutive >{mult}x run in sample: "
              f"{max(runs[mult])}h")

    for mult in (2.0, 1.5):
        panel(f"A) Knife gate, dedup 28d: run >{mult}x prev-24h mean, "
              f"up close each hour",
              [(f"{d}h", [i for i in range(len(hourly))
                          if runs[mult][i] == d]) for d in DURATIONS],
              dedup=True, gate_req=True)
    for mult in (2.0, 1.5):
        panel(f"A) Knife gate, dedup 28d: cumulative window >{mult}x "
              f"expected (baseline = 24h before window)",
              [(f"cum {w}h", cumulative_events(w, mult)) for w in WINDOWS],
              dedup=True, gate_req=True)
    for mult in (2.0, 1.5):
        panel(f"B) All hours 2020+, first-completion: run >{mult}x",
              [(f"{d}h", [i for i in range(len(hourly))
                          if runs[mult][i] == d]) for d in DURATIONS],
              start2020=True)
    panel("B) All hours 2020+, first-completion: cumulative >2x expected",
          [(f"cum {w}h", cumulative_events(w, 2.0)) for w in WINDOWS],
          start2020=True)
    panel("Robustness, knife gate dedup 28d: cumulative multiplier "
          "sensitivity around the 16-18h and 48h peaks",
          [(f"cum {w}h >{m}x", cumulative_events(w, m))
           for m in (1.8, 2.2) for w in (16, 17, 18, 48)],
          dedup=True, gate_req=True)
    print("\npublished anchors (Coinbase-aligned): 1h strict72 42.7% "
          "(994/2328), 2h 47.8% (221/462)")


if __name__ == "__main__":
    main()
