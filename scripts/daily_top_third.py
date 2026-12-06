#!/usr/bin/env python3
"""Daily top-third signal: interest-returned analogue on daily candles.

Question (user, Dec 7 2026): weekly interest-returned = week closes in top
third of range (loc>0.67) + value zone. Can the same signal on daily range
call the turn earlier? Round 18 tested loc>0.67 after a knife day
(37.9% alt, n=87). This round goes deeper: zone, depth, streaks,
confirmation variants, and the current-conditions cell (weekly knife active
+ early low already printed + daily loc>0.67, as on Dec 6 2026 loc 0.84).

Outcome: no low below episode low (lowest low prior 28d incl signal day)
in next 28d AND close higher at +30d (alt confidence, daily analogue of
weekly O1; strict day-low confidence also printed). Dedup 28d, raw shown.
Missed: entry vs lowest close prior 28d. Adverse: min close next 28d.

Usage: python3 scripts/daily_top_third.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import gate_flags, weekly_bars
from daily_turn import load_ohlc, evaluate, zone_flags, fmt


def build(days):
    o = [d[1] for d in days]; h = [d[2] for d in days]
    lo = [d[3] for d in days]; c = [d[4] for d in days]
    loc = [(c[i]-lo[i])/(h[i]-lo[i]) if h[i] > lo[i] else 0.5
           for i in range(len(days))]
    gate = gate_flags([(d[0], d[2], d[3], d[4]) for d in days])
    depth = []
    for i, cl in enumerate(c):
        mx = max(c[max(0, i-363):i+1])
        depth.append(cl/mx - 1)
    zone = zone_flags(days)
    wk = weekly_bars([(d[0], d[2], d[3], d[4]) for d in days])
    knife_close_idx = [w["i"] for w in wk if w["run"] >= 1]
    knife_week_low = {w["i"]: w["lo"] for w in wk if w["run"] >= 1}

    def first_top(i, thr=0.67):
        return loc[i] > thr and loc[i-1] <= thr

    rules = {k: [] for k in [
        "loc67_gate", "loc67_after_knife_day", "loc67_after_weekly_knife14",
        "loc67_zone", "loc67_depth30", "loc67_depth45",
        "loc67_zone_depth30", "loc67_zone_depth45",
        "loc67_2d", "loc67_3d", "loc67_2d_zone", "loc67_3d_zone",
        "loc67_above_prev_high", "loc67_green", "loc80", "loc80_zone",
        "loc80_depth45", "current_conditions", "current_conditions_loc80"]}
    for i in range(30, len(days)):
        if not gate[i]:
            continue
        if first_top(i):
            rules["loc67_gate"].append(i)
            if any(loc[j] < 0.33 and gate[j] for j in range(max(0, i-14), i)):
                rules["loc67_after_knife_day"].append(i)
            if any(0 < i-k <= 14 for k in knife_close_idx):
                rules["loc67_after_weekly_knife14"].append(i)
            if zone[i]:
                rules["loc67_zone"].append(i)
            if depth[i] <= -0.30:
                rules["loc67_depth30"].append(i)
            if depth[i] <= -0.45:
                rules["loc67_depth45"].append(i)
            if zone[i] and depth[i] <= -0.30:
                rules["loc67_zone_depth30"].append(i)
            if zone[i] and depth[i] <= -0.45:
                rules["loc67_zone_depth45"].append(i)
            if c[i] > h[i-1]:
                rules["loc67_above_prev_high"].append(i)
            if c[i] > o[i]:
                rules["loc67_green"].append(i)
            # current conditions: weekly knife close within prior 14d,
            # early low below knife week low printed after that close
            # and before signal day
            for k in knife_close_idx:
                if 0 < i-k <= 14 and any(
                        lo[j] < knife_week_low[k] for j in range(k+1, i)):
                    rules["current_conditions"].append(i)
                    if loc[i] > 0.8:
                        rules["current_conditions_loc80"].append(i)
                    break
        if loc[i] > 0.67 and loc[i-1] > 0.67 and loc[i-2] <= 0.67:
            rules["loc67_2d"].append(i)
            if zone[i]:
                rules["loc67_2d_zone"].append(i)
        if (loc[i] > 0.67 and loc[i-1] > 0.67 and loc[i-2] > 0.67
                and loc[i-3] <= 0.67):
            rules["loc67_3d"].append(i)
            if zone[i]:
                rules["loc67_3d_zone"].append(i)
        if loc[i] > 0.8 and loc[i-1] <= 0.8:
            rules["loc80"].append(i)
            if zone[i]:
                rules["loc80_zone"].append(i)
            if depth[i] <= -0.45:
                rules["loc80_depth45"].append(i)
    return rules


def main():
    for source in ["binance", "bitstamp"]:
        days = load_ohlc(source)
        print(f"\n## {source} {days[0][0]}..{days[-1][0]}")
        print("| rule | conf strict day-low | conf alt episode-low | n | "
              "med +30d | med +90d | missed | adverse | raw | pre-2023 alt | 2023+ alt |")
        print("|---|---|---|---:|---:|---:|---:|---:|---:|---|---|")
        for rule, fires in build(days).items():
            ev = evaluate(days, fires)
            def alt(s):
                return f"{s['conf_alt']:.1%} ({s['wins_alt']}/{s['n']})" if s else "n=0"
            print(f"| {rule} | {fmt(ev['all'])} | {ev['raw']} | "
                  f"{alt(ev['pre'])} | {alt(ev['post'])} |")
        print("comparator weekly interest: 72.7% (8/11) Binance / "
              "60.9% (14/23) Bitstamp, missed +10.4%")


if __name__ == "__main__":
    main()
