#!/usr/bin/env python3
"""Signal combinations with LTH (long-term holder) metrics, round 24.

Question (user, Dec 7 2026): "What if combine with ltr?" (LTH).
Rounds 18/21/22/23: daily/hourly turn signals and 4,060 brute-force
combos found nothing >=60% with n>=20 that survives holdout. LTH
on-chain state was only in the brute force as zone components
(below realized, MVRV<1, Puell, supply-in-profit) -- not LTH cost
basis, LTH supply trend, or LTH SOPR. This round adds those.

LTH features (Bitview, keyless; label date = true date + 2d, same
calibration as interest.py; asof with <=10d lookback, same convention
as the value zone; finalists re-checked with LTH lagged 1 extra day):
  price/LTH realized < 0.9 / < 1.0 / < 1.1
  LTH supply 30d change rising / falling
  LTH SOPR (1w) < 1   (long-term holders spending at a loss)
  STH realized > LTH realized, STH/LTH ratio > 1.2
  price < realized price (all holders, CoinMetrics; zone component)

Base signals (daily close entry, knife gate, dedup 28d):
  daily loc>0.67 first top-third day; volume spike day (hourly
  taker-buy >2x 24h mean, up hour, that UTC day); funding capitulation
  cross within 48h; weekly interest-returned (Fri loc>0.67 + zone,
  first of run); RSI>50 + volume spike + daily taker-buy >1.5x
  (least-bad r23); knife early-low state (weekly knife close <=14d ago
  and low below knife week low already printed).
Also LTH features alone as entry timing: first day in gate where
price crosses below LTH cost (and below 0.9x / 1.1x bands), first day
LTH SOPR <1, first day LTH supply 30d turns rising.

Outcome (uniform): confidence = no low below episode low (lowest low
prior 28d incl signal day) in next 28d AND close higher at +30d.
Median +30d/+90d, missed vs lowest close prior 28d, adverse = min
close next 28d. Train pre-2023 / holdout 2023+ reported for every row.
Bar: combo >=60% with n>=20 and holdout >=55%.

Usage: python3 scripts/lth_combos.py
"""
import datetime
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import gate_flags, weekly_bars, _get_json, _cached
from daily_turn import load_ohlc, evaluate
from brute_force import build_features, external_by_date
from interest import coinmetrics

GENESIS = datetime.date(2009, 1, 3)


def bitview_series(name):
    """date -> value; label date = true date + 2d (interest.py)."""
    j = _cached(f"bitview_{name}.json",
                lambda: _get_json(
                    f"https://bitview.space/api/series/{name}/day1"))
    out = {}
    for i, v in enumerate(j["data"]):
        if v:
            out[GENESIS + datetime.timedelta(days=i - 2)] = v
    return out


def realized_by_date():
    out = {}
    for row in coinmetrics():
        try:
            mvrv = float(row["CapMVRVCur"])
            mcap = float(row["CapMrktCurUSD"])
            sply = float(row["SplyCur"])
        except (KeyError, TypeError, ValueError):
            continue
        out[datetime.date.fromisoformat(row["time"][:10])] = \
            (mcap / mvrv) / sply
    return out


def asof_series(days, table, lag=0):
    """Per-day asof value (<=10d lookback), optional extra lag days."""
    out = []
    for d in days:
        date = d[0] - datetime.timedelta(days=lag)
        v = None
        for _ in range(10):
            if date in table:
                v = table[date]
                break
            date -= datetime.timedelta(days=1)
        out.append(v)
    return out


def lth_features(days, lag=0):
    c = [d[4] for d in days]
    lth = asof_series(days, bitview_series("lth_realized_price"), lag)
    sth = asof_series(days, bitview_series("sth_realized_price"), lag)
    supply = asof_series(days, bitview_series("lth_supply"), lag)
    sopr = asof_series(days, bitview_series("lth_sopr_1w"), lag)
    realized = asof_series(days, realized_by_date(), lag)
    F = {k: [False] * len(days) for k in [
        "px_lth_lt09", "px_lth_lt10", "px_lth_lt11",
        "lth_supply_rising30", "lth_supply_falling30",
        "lth_sopr_lt1", "sth_gt_lth", "sth_lth_gt12",
        "px_below_realized"]}
    for i in range(len(days)):
        if lth[i]:
            F["px_lth_lt09"][i] = c[i] < 0.9 * lth[i]
            F["px_lth_lt10"][i] = c[i] < lth[i]
            F["px_lth_lt11"][i] = c[i] < 1.1 * lth[i]
            if sth[i]:
                F["sth_gt_lth"][i] = sth[i] > lth[i]
                F["sth_lth_gt12"][i] = sth[i] > 1.2 * lth[i]
        if supply[i] and i >= 30 and supply[i - 30]:
            F["lth_supply_rising30"][i] = supply[i] > supply[i - 30]
            F["lth_supply_falling30"][i] = supply[i] < supply[i - 30]
        if sopr[i]:
            F["lth_sopr_lt1"][i] = sopr[i] < 1.0
        if realized[i]:
            F["px_below_realized"][i] = c[i] < realized[i]
    return F


def base_signals(days, ext):
    F, gate = build_features(days, ext)
    c = [d[4] for d in days]
    lo = [d[3] for d in days]
    loc = [(d[4] - d[3]) / (d[2] - d[3]) if d[2] > d[3] else 0.5
           for d in days]
    wk = weekly_bars([(d[0], d[2], d[3], d[4]) for d in days])
    bases = {k: [] for k in [
        "loc67", "vol_spike", "funding_cross48", "weekly_interest",
        "rsi50_vol", "knife_early_low"]}
    for i in range(30, len(days)):
        if not gate[i]:
            continue
        if loc[i] > 0.67 and loc[i - 1] <= 0.67:
            bases["loc67"].append(i)
        if F["vol_spike"][i]:
            bases["vol_spike"].append(i)
        if F["funding_cross48"][i]:
            bases["funding_cross48"].append(i)
        if F["rsi_gt50"][i] and F["vol_spike"][i] and F["vol_day15"][i]:
            bases["rsi50_vol"].append(i)
        if F["early_low"][i]:
            bases["knife_early_low"].append(i)
    # weekly interest: Fri loc>0.67 + zone, first of run (interest.py)
    in_run = False
    for w in wk:
        q = w["loc"] > 0.67 and F["zone"][w["i"]]
        if q and not in_run:
            bases["weekly_interest"].append(w["i"])
        in_run = q
    return bases, gate


def first_cross(days, gate, flags):
    """First day in gate where flag turns True (entry timing alone)."""
    return [i for i in range(30, len(days))
            if gate[i] and flags[i] and not flags[i - 1]]


def row(name, days, fires):
    ev = evaluate(days, fires)
    s, pre, post = ev["all"], ev["pre"], ev["post"]
    if not s:
        return f"| {name} | n=0 | 0 | | | | | {ev['raw']} | n=0 | n=0 |", None

    def cf(x):
        return f"{x['conf_alt']:.1%} ({x['wins_alt']}/{x['n']})" if x else "n=0"

    def pc(x):
        return f"{x:+.1%}" if x is not None else "n/d"

    line = (f"| {name} | {cf(s)} | {s['n']} | {pc(s['med30'])} | "
            f"{pc(s['med90'])} | {pc(s['missed'])} | {pc(s['adverse'])} | "
            f"{ev['raw']} | {cf(pre)} | {cf(post)} |")
    return line, ev


def main():
    ext = external_by_date()
    for source in ["binance", "bitstamp"]:
        days = load_ohlc(source)
        bases, gate = base_signals(days, ext)
        L = lth_features(days)
        print(f"\n## {source} {days[0][0]}..{days[-1][0]}, knife gate, "
              "dedup 28d, entry daily close")
        print("| rule | confidence | n | med +30d | med +90d | missed | "
              "adverse | raw | pre-2023 | 2023+ holdout |")
        print("|---|---:|---:|---:|---:|---:|---:|---:|---|---|")

        print("| **base signals alone** | | | | | | | | | |")
        for name, fires in bases.items():
            print(row(name, days, fires)[0])

        print("| **LTH alone, first cross in gate** | | | | | | | | | |")
        for name in ["px_lth_lt11", "px_lth_lt10", "px_lth_lt09",
                     "lth_sopr_lt1", "lth_supply_rising30",
                     "px_below_realized"]:
            print(row(f"first {name}", days,
                      first_cross(days, gate, L[name]))[0])

        print("| **base + LTH feature** | | | | | | | | | |")
        results = []
        for bname, fires in bases.items():
            for lname, flags in L.items():
                combo = [i for i in fires if flags[i]]
                line, ev = row(f"{bname} + {lname}", days, combo)
                print(line)
                if ev and ev["all"]:
                    results.append((f"{bname} + {lname}", ev))

        good = [(n, ev) for n, ev in results
                if ev["all"]["conf_alt"] >= 0.60 and ev["all"]["n"] >= 20
                and ev["post"] and ev["post"]["conf_alt"] >= 0.55]
        print(f"\ncombos >=60% n>=20 holdout>=55%: {len(good)}")
        for n, ev in good:
            print(f" GOOD {n}: {ev['all']['conf_alt']:.1%} "
                  f"n={ev['all']['n']} holdout "
                  f"{ev['post']['conf_alt']:.1%} ({ev['post']['wins_alt']}"
                  f"/{ev['post']['n']})")

        # lag sensitivity: best 5 combos by confidence with n>=20,
        # LTH features lagged 1 extra day
        cand = sorted([x for x in results if x[1]["all"]["n"] >= 20],
                      key=lambda x: -x[1]["all"]["conf_alt"])[:5]
        L1 = lth_features(days, lag=1)
        print("\nlag sensitivity (LTH +1d) for best combos n>=20:")
        for name, ev in cand:
            bname, lname = name.split(" + ")
            combo = [i for i in bases[bname] if L1[lname][i]]
            print(row(f"{name} [lag1]", days, combo)[0])


if __name__ == "__main__":
    main()
