#!/usr/bin/env python3
"""The knife detector: does a weak weekly close predict a new low?

Knife week = gate (close <= -10% from 364d max, or below falling 210d MA)
AND weekly close in the bottom third of the week's range (loc < 0.33).
Outcome: a new low (below the signal week's low) within 28 days.

Two price histories, both keyless: Bitstamp BTC/USD from 2014 and
Binance BTCUSDT from 2017. Also: conditional stats by run length k
(k-th consecutive knife week), and a loc>0.67 control group.

Usage: python3 scripts/knife.py [--csv data/knife_weeks.csv]
"""
import argparse
import csv
import statistics as st
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import binance_daily, bitstamp_daily, weekly_bars


def analyse(name, days):
    closes = [d[3] for d in days]
    lows = [d[2] for d in days]
    wk = weekly_bars(days)
    print(f"\n== {name}: {days[0][0]}..{days[-1][0]}, {len(days)} daily bars, "
          f"{len(wk)} complete weeks ==")

    def stats(sel, label):
        sel = [w for w in sel if w["i"] + 28 < len(days)]
        if not sel:
            print(f"{label}: n=0")
            return
        fail = [min(lows[w["i"] + 1:w["i"] + 29]) < w["lo"] for w in sel]
        r30 = [closes[w["i"] + 30] / w["close"] - 1 for w in sel if w["i"] + 30 < len(days)]
        r90 = [closes[w["i"] + 90] / w["close"] - 1 for w in sel if w["i"] + 90 < len(days)]
        print(f"{label}: n={len(sel)}  new-low-28d {st.mean(fail)*100:.1f}% "
              f"({sum(fail)}/{len(sel)})  median +30d {st.median(r30)*100:+.1f}%  "
              f"median +90d {st.median(r90)*100:+.1f}%")

    # First knife week of each run (the certified framing)
    stats([w for w in wk if w["run"] == 1], "knife, first week of run")
    # Every knife week
    stats([w for w in wk if w["run"] >= 1], "knife, all weeks")
    # By run length
    for k in [1, 2, 3, 4, 5]:
        sel = [w for w in wk if (w["run"] == k if k < 5 else w["run"] >= 5)]
        stats(sel, f"  run k={k}{'+' if k == 5 else ''}")
    # Long runs are rare: name the actual weeks so single-episode cells
    # are visible instead of hiding behind an n.
    for k in [4, 5]:
        sel = [w for w in wk
               if (w["run"] == k if k < 5 else w["run"] >= 5)
               and w["i"] + 28 < len(days)]
        print(f"  run k={k}{'+' if k == 5 else ''} weeks: "
              + ", ".join(str(w["fri"]) for w in sel))
    # Control: strong close inside the same gate
    stats([w for w in wk if w["gate"] and w["loc"] > 0.67],
          "control loc>0.67 in gate")
    # Depth split of first knife weeks
    firsts = [w for w in wk if w["run"] == 1]
    for lo_dd, hi_dd in [(-0.20, -0.10), (-0.35, -0.20), (-1.0, -0.35)]:
        sel = []
        for w in firsts:
            mx = max(closes[max(0, w["i"] - 363):w["i"] + 1])
            dd = w["close"] / mx - 1
            if lo_dd < dd <= hi_dd:
                sel.append(w)
        stats(sel, f"  first knife, drawdown {lo_dd*100:.0f}%..{hi_dd*100:.0f}%")
    return wk


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default=None, help="write every knife week to this CSV")
    args = ap.parse_args()
    wk_bitstamp = analyse("Bitstamp BTC/USD", bitstamp_daily())
    days_binance = binance_daily()
    analyse("Binance BTCUSDT", days_binance)
    if args.csv:
        closes = [d[3] for d in days_binance]
        lows = [d[2] for d in days_binance]
        wk = weekly_bars(days_binance)
        with open(args.csv, "w", newline="") as f:
            wr = csv.writer(f)
            wr.writerow(["week_ending_fri", "close", "week_low", "week_high",
                         "loc", "run_k", "new_low_28d", "ret_30d_pct", "ret_90d_pct"])
            for w in wk:
                if w["run"] == 0:
                    continue
                i = w["i"]
                nl = int(min(lows[i + 1:i + 29]) < w["lo"]) if i + 28 < len(days_binance) else ""
                r30 = f"{(closes[i+30]/w['close']-1)*100:.1f}" if i + 30 < len(days_binance) else ""
                r90 = f"{(closes[i+90]/w['close']-1)*100:.1f}" if i + 90 < len(days_binance) else ""
                wr.writerow([w["fri"], round(w["close"]), round(w["lo"]), round(w["hi"]),
                             f"{w['loc']:.3f}", w["run"], nl, r30, r90])
        print(f"\nwrote {args.csv}")


if __name__ == "__main__":
    main()
