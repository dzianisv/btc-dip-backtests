#!/usr/bin/env python3
"""Fear & Greed Index as BTC entry/attention signal (round 27).

Question (user, Dec 7 2026): what about the Fear & Greed Index?
Earlier rounds called it dead without quotable numbers; this script
produces the numbers.

Data: alternative.me Fear & Greed history (keyless,
https://api.alternative.me/fng/?limit=0, daily from 2018-02-01),
Binance BTCUSDT daily bars. The index value dated day d is treated
as known at day d's close (entry at that close); a lag-1 sensitivity
(value of day d-1) is printed for the threshold rows.

Context: knife gate (daily close <= -10% from trailing 364d max
close OR below falling 210d MA), same as combos.py. All-days panel
printed for the threshold rows as control.

Rules (first completion, dedup 28d: first fire, next >28d later):
  first entry below 10/15/20/25 (extreme fear = <25);
  3/5/7/14 consecutive days in extreme fear (<25), fire on day k;
  exit from extreme fear: cross back above 20 / above 25;
  rise of +10 / +20 points from the 28d low (low < 25), first day
  the rise reaches the threshold.
Combos (F&G extreme fear as filter on known signals):
  funding capitulation cross (funding.py rule) with F&G <25 / <20
  on the cross day, and min F&G of prior 7d < 25;
  interest returned (weekly loc>0.67 + value zone, interest.py)
  with F&G <25 on the Friday;
  cumulative volume 17h >2x expected (volume_duration.py rule)
  with F&G <25 on the event day.

Outcomes (uniform): conf28 = no daily low below the episode low
(lowest low of the prior 28 days incl. signal day) in the next 28d
AND close higher at +30d; win30 = close higher at +30d; median
+30d/+90d; missed = entry vs lowest close of prior 28 days;
adverse = min close of next 28d vs entry. Holdout = 2023+.
Only fires with +30d of data are scored.

Verdict bar: good confidence = >=60% with n>=20 and holdout >=55%.

Usage: python3 scripts/fear_greed.py
"""
import csv
import datetime
import os
import statistics as st
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import CACHE, binance_daily, gate_flags, weekly_bars, _get_json, _cached

HOUR = 3600


def fear_greed():
    def load():
        return _get_json("https://api.alternative.me/fng/?limit=0")["data"]
    rows = _cached("fear_greed.json", load)
    out = {}
    for r in rows:
        d = datetime.datetime.fromtimestamp(
            int(r["timestamp"]), datetime.timezone.utc).date()
        out[d] = int(r["value"])
    return out


def main():
    days = binance_daily()
    dates = [d[0] for d in days]
    didx = {d: i for i, d in enumerate(dates)}
    closes = [d[3] for d in days]
    lows = [d[2] for d in days]
    gate = gate_flags(days)
    fg_map = fear_greed()
    fg = [fg_map.get(d) for d in dates]
    latest = max(fg_map)
    print(f"Fear & Greed {min(fg_map)}..{latest}, latest {latest} = "
          f"{fg_map[latest]}")
    print(f"Binance daily {dates[0]}..{dates[-1]}")

    def dedup(idxs):
        out, last = [], None
        for i in sorted(idxs):
            if last is None or (dates[i] - dates[last]).days > 28:
                out.append(i)
                last = i
        return out

    def score(idxs):
        rows = []
        for i in dedup(idxs):
            if i + 30 >= len(days) or i < 28:
                continue
            ep_low = min(lows[i - 27:i + 1])
            conf = (min(lows[i + 1:i + 29]) >= ep_low
                    and closes[i + 30] > closes[i])
            rows.append(dict(
                i=i, conf=conf, win30=closes[i + 30] > closes[i],
                r30=closes[i + 30] / closes[i] - 1,
                r90=(closes[i + 90] / closes[i] - 1
                     if i + 90 < len(days) else None),
                missed=closes[i] / min(closes[i - 28:i]) - 1,
                adverse=min(closes[i + 1:i + 29]) / closes[i] - 1,
                hold=dates[i] >= datetime.date(2023, 1, 1)))
        return rows

    def fmt(rows):
        if not rows:
            return "n=0"
        n = len(rows)
        conf = sum(r["conf"] for r in rows)
        win = sum(r["win30"] for r in rows)
        hold = [r for r in rows if r["hold"]]
        h = (f"{100*st.mean([r['conf'] for r in hold]):.1f}% "
             f"({sum(r['conf'] for r in hold)}/{len(hold)})"
             if hold else "n=0")
        r90 = [r["r90"] for r in rows if r["r90"] is not None]
        return (f"conf28 {100*conf/n:.1f}% ({conf}/{n}) | "
                f"win30 {100*win/n:.1f}% | "
                f"med+30 {100*st.median([r['r30'] for r in rows]):+.1f}% | "
                f"med+90 {100*st.median(r90):+.1f}% (n={len(r90)}) | "
                f"missed {100*st.median([r['missed'] for r in rows]):+.1f}% | "
                f"adverse {100*st.median([r['adverse'] for r in rows]):+.1f}% | "
                f"holdout conf28 {h}")

    def events(vals, gated=True):
        """Rule name -> event day indices for F&G series vals aligned
        to dates (None = missing)."""
        ev = {}
        for t in (10, 15, 20, 25):
            ev[f"first entry F&G<{t}"] = [
                i for i in range(1, len(days))
                if vals[i] is not None and vals[i] < t
                and (vals[i - 1] is None or vals[i - 1] >= t)
                and (gate[i] or not gated)]
        run = 0
        runs = []
        for i in range(len(days)):
            run = run + 1 if (vals[i] is not None and vals[i] < 25) else 0
            runs.append(run)
        for k in (3, 5, 7, 14):
            ev[f"{k} days in extreme fear (<25)"] = [
                i for i in range(len(days))
                if runs[i] == k and (gate[i] or not gated)]
        for t in (20, 25):
            ev[f"exit cross above {t}"] = [
                i for i in range(1, len(days))
                if vals[i] is not None and vals[i - 1] is not None
                and vals[i - 1] < t <= vals[i]
                and (gate[i] or not gated)]
        for rise in (10, 20):
            idxs, prev = [], False
            for i in range(len(days)):
                cond = False
                if i >= 28 and vals[i] is not None:
                    window = [v for v in vals[i - 28:i] if v is not None]
                    if window and min(window) < 25:
                        cond = vals[i] - min(window) >= rise
                if cond and not prev and (gate[i] or not gated):
                    idxs.append(i)
                prev = cond
            ev[f"rise +{rise} pts from 28d low (<25)"] = idxs
        return ev

    # base rate: every gate day (overlapping, context only)
    base = score([i for i in range(len(days)) if gate[i] and fg[i] is not None])
    # score() dedups; for base use raw overlapping computation
    raw = [i for i in range(28, len(days) - 30) if gate[i] and fg[i] is not None]
    bconf = [min(lows[i + 1:i + 29]) >= min(lows[i - 27:i + 1])
             and closes[i + 30] > closes[i] for i in raw]
    bwin = [closes[i + 30] > closes[i] for i in raw]
    print(f"\nBase rate, all gate days (overlapping): conf28 "
          f"{100*st.mean(bconf):.1f}%, win30 {100*st.mean(bwin):.1f}%, "
          f"days={len(raw)}")

    print("\n== Knife gate context, dedup 28d ==")
    for name, idxs in events(fg).items():
        print(f"{name}: {fmt(score(idxs))}")

    print("\n== All days (control), threshold rows ==")
    for name, idxs in events(fg, gated=False).items():
        if name.startswith("first entry"):
            print(f"{name}: {fmt(score(idxs))}")

    print("\n== Lag-1 sensitivity (value of prior day), gate ==")
    fg_lag = [None] + fg[:-1]
    for name, idxs in events(fg_lag).items():
        if name.startswith("first entry"):
            print(f"{name}: {fmt(score(idxs))}")

    print("\n== Combos: F&G extreme fear as filter ==")
    # funding capitulation cross
    try:
        from funding import load_funding, find_fires
        funding = load_funding(Path(CACHE))
        crosses = find_fires(funding)["capitulation cross"]
        cross_days = []
        for ts in crosses:
            d = datetime.datetime.fromtimestamp(
                ts, datetime.timezone.utc).date()
            if d in didx:
                cross_days.append(didx[d])
        print(f"funding cross alone (daily entry): {fmt(score(cross_days))}")
        for t in (25, 20):
            sel = [i for i in cross_days if fg[i] is not None and fg[i] < t]
            print(f"funding cross + F&G<{t} same day: {fmt(score(sel))}")
        sel = [i for i in cross_days
               if any(fg[j] is not None and fg[j] < 25
                      for j in range(max(0, i - 7), i + 1))]
        print(f"funding cross + F&G<25 within prior 7d: {fmt(score(sel))}")
    except Exception as e:
        print(f"funding combo unavailable: {e}")

    # interest returned
    try:
        from interest import coinmetrics, bitview_supply_in_profit
        cm, iss = {}, []
        for row in coinmetrics():
            date = datetime.date.fromisoformat(row["time"][:10])
            try:
                mvrv = float(row["CapMVRVCur"]); mcap = float(row["CapMrktCurUSD"])
                sply = float(row["SplyCur"]); iss_usd = float(row["IssTotUSD"])
            except (KeyError, TypeError, ValueError):
                continue
            iss.append((date, iss_usd))
            cm[date] = dict(mvrv=mvrv, sply=sply,
                            realized=(mcap / mvrv) / sply)
        iss.sort()
        iss_vals = [v for _, v in iss]
        puell = {date: iss_vals[i] / (sum(iss_vals[i - 364:i + 1]) / 365)
                 for i, (date, _) in enumerate(iss) if i >= 364}
        sip = bitview_supply_in_profit()

        def asof(table, date):
            d = date
            for _ in range(10):
                if d in table:
                    return table[d]
                d -= datetime.timedelta(days=1)
            return None

        signals, in_run = [], False
        for w in weekly_bars(days):
            row, p, s = asof(cm, w["fri"]), asof(puell, w["fri"]), asof(sip, w["fri"])
            checks = []
            if row:
                checks += [row["mvrv"] < 1.0, w["close"] <= 1.10 * row["realized"]]
            if p is not None:
                checks.append(p < 0.5)
            if s is not None and row:
                checks.append(s / row["sply"] < 0.55)
            qualifies = w["loc"] > 0.67 and len(checks) >= 2 and sum(checks) >= 2
            if qualifies and not in_run:
                signals.append(w["i"])
            in_run = qualifies
        print(f"interest returned alone: {fmt(score(signals))}")
        sel = [i for i in signals if fg[i] is not None and fg[i] < 25]
        print(f"interest returned + F&G<25: {fmt(score(sel))}")
    except Exception as e:
        print(f"interest combo unavailable: {e}")

    # cumulative volume 17h >2x expected
    try:
        hourly = []
        with open(Path(CACHE) / "binance_btcusdt_1h.csv") as f:
            for r in csv.DictReader(f):
                hourly.append((int(r["open_time_ms"]) // 1000,
                               float(r["open"]), float(r["close"]),
                               float(r["taker_buy_volume"])))
        tb = [r[3] for r in hourly]
        pref = [0.0]
        for x in tb:
            pref.append(pref[-1] + x)
        ev_days, prev = [], False
        W = 17
        for i in range(len(hourly)):
            cond = False
            if i >= W + 24:
                window = pref[i + 1] - pref[i + 1 - W]
                base_mean = (pref[i + 1 - W] - pref[i + 1 - W - 24]) / 24
                cond = (window > 2 * W * base_mean
                        and hourly[i][2] > hourly[i - W + 1][1]
                        and hourly[i][0] - hourly[i - W + 1][0] == (W - 1) * HOUR)
            if cond and not prev:
                d = datetime.datetime.fromtimestamp(
                    hourly[i][0], datetime.timezone.utc).date()
                if d in didx and gate[didx[d]]:
                    ev_days.append(didx[d])
            prev = cond
        print(f"cum volume 17h alone (daily entry): {fmt(score(ev_days))}")
        sel = [i for i in ev_days if fg[i] is not None and fg[i] < 25]
        print(f"cum volume 17h + F&G<25: {fmt(score(sel))}")
    except Exception as e:
        print(f"volume combo unavailable: {e}")


if __name__ == "__main__":
    main()
