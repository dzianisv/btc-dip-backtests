#!/usr/bin/env python3
"""Knife rule under current conditions (round 19).

The certified knife stat (weekly loc<0.33 in gate -> new low within 28d,
87.4% Binance first-of-run) is unconditional. This script asks whether it
still holds when: the new low already printed in the first 7 days, depth
is beyond -50%, the fall is already many weeks old economically (gate
duration, no bounce reset), the value zone holds, or price is already
below realized / LTH cost.

Primary framing matches the certified stat: first knife week of each run
(run == 1). "Another low" = a low below the early low (min of signal-week
low and days 1-7 lows), in days 8-28 / 8-56 after the Friday close.

Value zone: same 4 checks as interest.py (>=2 of MVRV<1, Puell<0.5,
supply-in-profit<55%, price<=1.10x realized), asof the Friday close.
Realized price from CoinMetrics, LTH realized from Bitview (label-2d).

Usage: python3 scripts/knife_conditions.py
"""
import datetime
import os
import statistics as st
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import binance_daily, bitstamp_daily, weekly_bars, _get_json, _cached
from interest import coinmetrics, bitview_supply_in_profit


def onchain():
    """date -> dict(mvrv, realized, sply, lth); puell and sip separate."""
    cm, iss = {}, []
    for row in coinmetrics():
        date = datetime.date.fromisoformat(row["time"][:10])
        try:
            mvrv = float(row["CapMVRVCur"])
            mcap = float(row["CapMrktCurUSD"])
            sply = float(row["SplyCur"])
            iss_usd = float(row["IssTotUSD"])
        except (KeyError, TypeError, ValueError):
            continue
        iss.append((date, iss_usd))
        cm[date] = dict(mvrv=mvrv, sply=sply, realized=(mcap / mvrv) / sply)
    iss.sort()
    vals = [v for _, v in iss]
    puell = {d: vals[i] / (sum(vals[i - 364:i + 1]) / 365)
             for i, (d, _) in enumerate(iss) if i >= 364}
    genesis = datetime.date(2009, 1, 3)
    j = _cached("bitview_lth.json",
                lambda: _get_json("https://bitview.space/api/series/"
                                  "lth_realized_price/day1"))
    for i, v in enumerate(j["data"]):
        if v:
            cm.setdefault(genesis + datetime.timedelta(days=i - 2), {})["lth"] = v
    return cm, puell, bitview_supply_in_profit()


def asof(table, date):
    for _ in range(10):
        if date in table:
            return table[date]
        date -= datetime.timedelta(days=1)
    return None


def enrich(days, cm, puell, sip):
    closes = [d[3] for d in days]
    wk = weekly_bars(days)
    gate_run = 0
    for w in wk:
        gate_run = gate_run + 1 if w["gate"] else 0
        w["gate_weeks"] = gate_run
        mx = max(closes[max(0, w["i"] - 363):w["i"] + 1])
        w["dd"] = w["close"] / mx - 1
        row = asof(cm, w["fri"])
        p = asof(puell, w["fri"])
        s = asof(sip, w["fri"])
        checks = []
        if row and "mvrv" in row:
            checks += [row["mvrv"] < 1.0, w["close"] <= 1.10 * row["realized"]]
        if p is not None:
            checks.append(p < 0.5)
        if s is not None and row and "sply" in row:
            checks.append(s / row["sply"] < 0.55)
        w["zone_true"] = sum(checks)
        w["zone_known"] = len(checks)
        w["realized"] = row.get("realized") if row else None
        w["lth"] = row.get("lth") if row else None
    return wk


def stats(days, sel, label):
    closes = [d[3] for d in days]
    lows = [d[2] for d in days]
    sel = [w for w in sel if w["i"] + 28 < len(days)]
    if not sel:
        print(f"{label}: n=0")
        return
    nl = [min(lows[w["i"] + 1:w["i"] + 29]) < w["lo"] for w in sel]
    r30 = [closes[w["i"] + 30] / w["close"] - 1 for w in sel
           if w["i"] + 30 < len(days)]
    r90 = [closes[w["i"] + 90] / w["close"] - 1 for w in sel
           if w["i"] + 90 < len(days)]
    print(f"{label}: n={len(sel)}  new-low-28d {st.mean(nl)*100:.1f}% "
          f"({sum(nl)}/{len(sel)})  median +30d {st.median(r30)*100:+.1f}%  "
          f"median +90d {st.median(r90)*100:+.1f}% (n90={len(r90)})")


def another_low(days, sel, label):
    """sel: knife weeks where early low already printed (days 1-7)."""
    closes = [d[3] for d in days]
    lows = [d[2] for d in days]
    for end in (28, 56):
        s = [w for w in sel if w["i"] + end < len(days)]
        if not s:
            print(f"{label} days 8-{end}: n=0")
            continue
        hits, depth = [], []
        for w in s:
            early = min(w["lo"], min(lows[w["i"] + 1:w["i"] + 8]))
            later = min(lows[w["i"] + 8:w["i"] + end + 1])
            hits.append(later < early)
            depth.append(later / early - 1)
        r30 = [closes[w["i"] + 30] / w["close"] - 1 for w in s
               if w["i"] + 30 < len(days)]
        r90 = [closes[w["i"] + 90] / w["close"] - 1 for w in s
               if w["i"] + 90 < len(days)]
        und = [d for d, h in zip(depth, hits) if h]
        und_s = f"{st.median(und)*100:.1f}%" if und else "n/a"
        print(f"{label} another-low days 8-{end}: {st.mean(hits)*100:.1f}% "
              f"({sum(hits)}/{len(s)})  median later-low vs early-low "
              f"{st.median(depth)*100:+.1f}%  median undershoot when it "
              f"happens {und_s}  median +30d "
              f"{st.median(r30)*100:+.1f}%  +90d {st.median(r90)*100:+.1f}% "
              f"(n90={len(r90)})")


def wilson_ci(k, n, z=1.96):
    """Wilson 95% interval for k/n, in percent."""
    import math
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    m = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return ((c - m) / d * 100, (c + m) / d * 100)


def first_in_cluster(days, sel, label):
    """First-in-cluster another-low rate: sel is knife weeks where the
    early low already printed. Cases whose Friday closes are <56 days
    apart (chained) share overlapping 28-day outcome windows and belong
    to the same fall — count only the first case per cluster. The pooled
    rate double-counts such repeats (e.g. the 2018 bear market
    contributed 13 first-knife weeks in one gate episode). The rate is
    conditional on the early low having printed in days 1-7 and the
    fall surviving to day 8."""
    closes = [d[3] for d in days]
    lows = [d[2] for d in days]
    s = [w for w in sel if w["i"] + 28 < len(days)]
    if not s:
        print(f"{label}: n=0")
        return
    cl = []
    prev = None
    for w in s:
        if prev is None or (w["fri"] - prev).days > 56:
            cl.append(w)
        prev = w["fri"]
    hits, und, r30, r90 = [], [], [], []
    for w in cl:
        early = min(w["lo"], min(lows[w["i"] + 1:w["i"] + 8]))
        later = min(lows[w["i"] + 8:w["i"] + 29])
        hit = later < early
        hits.append(hit)
        if hit:
            und.append(later / early - 1)
        if w["i"] + 30 < len(days):
            r30.append(closes[w["i"] + 30] / w["close"] - 1)
        if w["i"] + 90 < len(days):
            r90.append(closes[w["i"] + 90] / w["close"] - 1)
    k = sum(hits)
    lo, hi = wilson_ci(k, len(cl))
    print(f"{label} first-in-cluster n={len(cl)} "
          f"another-low days 8-28 {k / len(cl) * 100:.1f}% ({k}/{len(cl)}) "
          f"Wilson 95% {lo:.1f}-{hi:.1f}%  "
          f"median undershoot {st.median(und) * 100:.1f}% "
          f"(n={len(und)})  median +30d "
          f"{st.median(r30) * 100:+.1f}%  +90d {st.median(r90) * 100:+.1f}%")


def lump_vs_dca(days, sel, label):
    """Lump at Friday close vs 5 weekly tranches (days 0,7,14,21,28),
    value at +90d and +180d, cash at par. Median and DCA win share."""
    closes = [d[3] for d in days]
    for horizon in (90, 180):
        s = [w for w in sel if w["i"] + horizon < len(days)]
        if not s:
            print(f"{label} lump-vs-DCA +{horizon}d: n=0")
            continue
        lump = [closes[w["i"] + horizon] / w["close"] - 1 for w in s]
        dca = []
        for w in s:
            units = sum(0.2 / closes[w["i"] + 7 * k] for k in range(5))
            dca.append(units * closes[w["i"] + horizon] - 1)
        wins = st.mean([d > l for d, l in zip(dca, lump)])
        print(f"{label} +{horizon}d: n={len(s)}  lump median "
              f"{st.median(lump)*100:+.1f}%  DCA5w median "
              f"{st.median(dca)*100:+.1f}%  DCA beats lump {wins*100:.0f}%")


def analyse(name, days, cm, puell, sip):
    lows = [d[2] for d in days]
    wk = enrich(days, cm, puell, sip)
    firsts = [w for w in wk if w["run"] == 1]
    print(f"\n== {name}: {days[0][0]}..{days[-1][0]}, "
          f"first-knife weeks {len(firsts)} ==")
    stats(days, firsts, "knife first-of-run (certified framing)")

    print("-- 1. new low already printed in first 7 days --")
    early = [w for w in firsts if w["i"] + 7 < len(days)
             and min(lows[w["i"] + 1:w["i"] + 8]) < w["lo"]]
    no_early = [w for w in firsts if w["i"] + 7 < len(days)
                and min(lows[w["i"] + 1:w["i"] + 8]) >= w["lo"]]
    print(f"early new low printed: {len(early)} of "
          f"{len(early) + len(no_early)} first-knife weeks")
    another_low(days, early, "  early-low cases:")
    stats(days, no_early, "  no early low (contrast)")

    print("-- 2. depth at Friday close (vs trailing 364d max close) --")
    for lo, hi, lab in [(-0.10, 1.0, "shallower than -10% (MA gate)"),
                        (-0.30, -0.10, "-10..-30%"),
                        (-0.50, -0.30, "-30..-50%"),
                        (-1.0, -0.50, "deeper than -50%")]:
        stats(days, [w for w in firsts if lo < w["dd"] <= hi], f"  depth {lab}")

    print("-- 3. economic duration: consecutive gate weeks at close --")
    for lo, hi, lab in [(1, 1, "gate week 1"), (2, 3, "gate weeks 2-3"),
                        (4, 5, "gate weeks 4-5"), (6, 999, "gate weeks 6+")]:
        stats(days, [w for w in firsts if lo <= w["gate_weeks"] <= hi],
              f"  {lab}")

    print("-- 4. value zone at Friday close --")
    known = [w for w in firsts if w["zone_known"] >= 3]
    stats(days, [w for w in known if w["zone_true"] >= 2], "  zone >=2/4")
    stats(days, [w for w in known if w["zone_true"] < 2], "  zone <2/4")

    print("-- 5. price vs cost basis at Friday close --")
    stats(days, [w for w in firsts if w["realized"]
                 and w["close"] < w["realized"]], "  below realized price")
    stats(days, [w for w in firsts if w["realized"]
                 and w["close"] >= w["realized"]], "  at/above realized price")
    stats(days, [w for w in firsts if w["lth"] and w["close"] < w["lth"]],
          "  below LTH realized")
    stats(days, [w for w in firsts if w["lth"] and w["close"] >= w["lth"]],
          "  at/above LTH realized")

    print("-- 6. combined current-conditions cells --")
    deep_early = [w for w in early if w["dd"] < -0.45]
    print("  depth <-45% AND early low, weeks: "
          + ", ".join(str(w["fri"]) for w in deep_early))
    another_low(days, deep_early, "  depth<-45% + early low:")
    deep_zone_early = [w for w in deep_early if w["zone_true"] >= 2]
    print("  + zone>=2/4, weeks: "
          + ", ".join(str(w["fri"]) for w in deep_zone_early))
    another_low(days, deep_zone_early, "  depth<-45% + zone + early low:")
    old_deep = [w for w in firsts if w["dd"] < -0.45 and w["gate_weeks"] >= 6]
    stats(days, old_deep, "  depth<-45% AND gate weeks 6+")

    print("-- 7. lump vs DCA5w inside the deep cells --")
    lump_vs_dca(days, [w for w in firsts if w["dd"] <= -0.50],
                "  knife depth<=-50%")
    lump_vs_dca(days, deep_early, "  depth<-45% + early low")

    print("-- 8. first-in-cluster another-low (Dec 13, 2026 correction) --")
    first_in_cluster(days, early, "  early-low cases:")
    first_in_cluster(days, deep_early, "  depth<-45% + early low:")


def main():
    cm, puell, sip = onchain()
    analyse("Binance BTCUSDT", binance_daily(), cm, puell, sip)
    analyse("Bitstamp BTC/USD", bitstamp_daily(), cm, puell, sip)


if __name__ == "__main__":
    main()
