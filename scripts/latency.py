#!/usr/bin/env python3
"""Turn-signal latency: how much of the dip does confirmation miss?

Signal: first weekly close in the top third of the week (loc > 0.67) that
ends a knife episode (gate + loc<0.33 weeks). Measures signal close vs the
prior 28-day low (bounce already missed) and remaining +30d/+90d return.
Also entry price vs episode low for three entry styles per knife episode:
lump at first knife close, ladder -10/-20/-30%, buy at the turn signal.

Note: this is the plain loc>0.67 signal without the value-zone filter
(MVRV/Puell/supply-in-profit/realized price). With the filter the sample
shrinks to n=17 (see article); latency is measured on the larger sample.

Usage: python3 scripts/latency.py
"""
import os
import statistics as st
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import binance_daily, weekly_bars


def summ(name, vals):
    if not vals:
        print(f"{name}: n=0")
        return
    vals = sorted(vals)
    q = lambda p: vals[min(len(vals) - 1, int(p * len(vals)))]
    print(f"{name}: n={len(vals)} median {st.median(vals)*100:+.1f}% "
          f"p25 {q(.25)*100:+.1f}% p75 {q(.75)*100:+.1f}%")


def main():
    days = binance_daily()
    closes = [d[3] for d in days]
    lows = [d[2] for d in days]
    wk = weekly_bars(days)
    print(f"Binance BTCUSDT daily {days[0][0]}..{days[-1][0]}")

    # Knife episodes: start at first knife week, end at loc>0.67 or gate clear
    episodes, cur = [], None
    for w in wk:
        if w["run"] >= 1 and cur is None:
            cur = dict(start=w)
        elif cur is not None and (not w["gate"] or w["loc"] > 0.67):
            cur["end"] = w
            episodes.append(cur)
            cur = None
    print(f"knife episodes closed: {len(episodes)}")

    missed, remain30, remain90 = [], [], []
    for e in episodes:
        w = e["end"]
        if w["loc"] <= 0.67:
            continue
        i = w["i"]
        missed.append(w["close"] / min(closes[max(0, i - 27):i + 1]) - 1)
        if i + 30 < len(closes):
            remain30.append(closes[i + 30] / w["close"] - 1)
        if i + 90 < len(closes):
            remain90.append(closes[i + 90] / w["close"] - 1)
    print("\nTurn signal (weekly loc>0.67 ending a knife episode):")
    summ("bounce missed (signal close vs prior 28d low close)", missed)
    summ("remaining +30d", remain30)
    summ("remaining +90d", remain90)

    jumps = [max(closes[w["i"] + 1:w["i"] + 8]) / w["close"] - 1
             for w in wk if w["run"] >= 1 and w["i"] + 7 < len(closes)]
    summ("max rise within 7d after a knife-week close", jumps)

    strat = {k: ([], []) for k in ["lump at 1st knife close",
                                   "ladder -10/-20/-30",
                                   "buy at turn signal"]}
    for e in episodes:
        i0, p0 = e["start"]["i"], e["start"]["close"]
        end_i = e["end"]["i"]
        ep_low = min(lows[i0:end_i + 1])
        horizon = min(end_i + 90, len(closes) - 1)
        strat["lump at 1st knife close"][0].append(p0 / ep_low - 1)
        strat["lump at 1st knife close"][1].append(closes[horizon] / p0 - 1)
        fills, spent = [], 0.0
        for f in [1.0, 0.9, 0.8, 0.7]:
            lvl = p0 * f
            if any(lows[i] <= lvl for i in range(i0, horizon + 1)):
                fills.append(lvl)
                spent += 0.25
        if fills:
            avg = spent / sum(0.25 / f for f in fills)
            strat["ladder -10/-20/-30"][0].append(avg / ep_low - 1)
            strat["ladder -10/-20/-30"][1].append(spent * (closes[horizon] / avg - 1))
        if e["end"]["loc"] > 0.67:
            pt = e["end"]["close"]
            strat["buy at turn signal"][0].append(pt / ep_low - 1)
            strat["buy at turn signal"][1].append(closes[horizon] / pt - 1)
    print("\nEntry styles per knife episode (entry vs episode low; "
          "return to episode end +90d, ladder unfilled = cash):")
    for k, (a, b) in strat.items():
        summ(k + " entry above ep. low", a)
        summ(k + " return", b)


if __name__ == "__main__":
    main()
