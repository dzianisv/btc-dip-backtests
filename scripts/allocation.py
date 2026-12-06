#!/usr/bin/env python3
"""How to deploy cash into a dip: ladder vs DCA vs lump sum.

Episode: first close <= --anchor (default 0.62) of the trailing 364-day max
close. Example: BTC peak ~97k, anchor 0.62 -> start near 60k. Episodes are
>=180 days apart and need +180d of forward data. Default total $100,000 (article example size; percentages scale linearly).

Strategies: lump at start; ladder of limit levels step% below start
(fill when the daily low touches the level within 180d); weekly DCA.
Value at +90d/+180d includes unspent cash at par. No fees/slippage.

Usage: python3 scripts/allocation.py [--total 100000] [--anchor 0.62]
       [--csv data/allocation_episodes.csv] [--sweep] [--cost-basis]
"""
import argparse
import csv
import os
import statistics as st
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import binance_daily


def episodes(days, anchor):
    closes = [d[3] for d in days]
    eps, last = [], -999
    for i, c in enumerate(closes):
        mx = max(closes[max(0, i - 363):i + 1])
        if c <= anchor * mx and i - last > 180 and i + 180 < len(closes):
            eps.append(i)
            last = i
    return eps


def ladder(days, i0, step, n, growth, total):
    closes = [d[3] for d in days]
    lows = [d[2] for d in days]
    p0 = closes[i0]
    w = [growth ** k for k in range(n)]
    s = sum(w)
    btc = spent = 0.0
    for k in range(n):
        lvl = p0 * (1 - step) ** k
        amt = total * w[k] / s
        if any(lows[i] <= lvl for i in range(i0, i0 + 180)):
            btc += amt / lvl
            spent += amt
    return btc, spent


def dca(days, i0, weeks, total):
    closes = [d[3] for d in days]
    per = total / weeks
    btc = spent = 0.0
    for k in range(weeks):
        i = i0 + 7 * k
        if i < i0 + 180:
            btc += per / closes[i]
            spent += per
    return btc, spent


def score(days, eps, fn, total):
    closes = [d[3] for d in days]
    v90, v180, dep = [], [], []
    for i0 in eps:
        btc, spent = fn(i0)
        v90.append((btc * closes[i0 + 90] + total - spent) / total - 1)
        v180.append((btc * closes[i0 + 180] + total - spent) / total - 1)
        dep.append(spent / total)
    return st.median(v90), st.median(v180), min(v180), st.median(dep)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--total", type=float, default=100000)
    ap.add_argument("--anchor", type=float, default=0.62)
    ap.add_argument("--csv", default=None)
    ap.add_argument("--cost-basis", action="store_true",
                    help="also test cost-basis (STH/realized/LTH) and MVRV-band ladders")
    ap.add_argument("--sweep", action="store_true",
                    help="also sweep ladder step/tranches/growth and DCA lengths")
    args = ap.parse_args()
    days = binance_daily()
    closes = [d[3] for d in days]
    lows = [d[2] for d in days]
    eps = episodes(days, args.anchor)
    print(f"Binance BTCUSDT daily {days[0][0]}..{days[-1][0]}")
    print(f"Episodes (first close <= {args.anchor:.0%} of 364d max, >=180d apart): "
          f"n={len(eps)}")
    for i0 in eps:
        print(f"  {days[i0][0]}  start {closes[i0]:,.0f}  "
              f"180d low {min(lows[i0:i0+180]):,.0f}")

    strategies = {
        "lump": lambda i0: (args.total / closes[i0], args.total),
        "ladder step12.5% x5 flat": lambda i0: ladder(days, i0, 0.125, 5, 1.0, args.total),
        "ladder step12% x5 flat": lambda i0: ladder(days, i0, 0.12, 5, 1.0, args.total),
        "ladder step10% x5 growing": lambda i0: ladder(days, i0, 0.10, 5, 1.25, args.total),
        "dca 5w": lambda i0: dca(days, i0, 5, args.total),
        "dca 10w": lambda i0: dca(days, i0, 10, args.total),
        "dca 20w": lambda i0: dca(days, i0, 20, args.total),
    }
    # Dollar layout of the example: 5 flat tranches, step 12.5%, from 60,000
    print(f"\nExample layout, ${args.total:,.0f} total, ladder step 12.5% x5 flat "
          f"from a 60,000 start:")
    for k in range(5):
        print(f"  tranche {k+1}: ${args.total/5:,.0f} at {60000*(1-0.125)**k:,.0f}")
    print(f"  DCA variants: 5w = ${args.total/5:,.0f}/week, "
          f"10w = ${args.total/10:,.0f}/week, 20w = ${args.total/20:,.0f}/week")
    print(f"  Cost-basis ladder: 3 x ${args.total/3:,.0f} at STH / realized / LTH levels")
    print(f"  MVRV-band ladder: 4 x ${args.total/4:,.0f} at MVRV 1.0 / 0.9 / 0.8 / 0.7")

    print(f"\n{'strategy':28s} {'med+90d':>8s} {'med+180d':>9s} {'worst180':>9s} "
          f"{'deployed $':>11s} {'cash $':>9s} {'value180 $':>11s}")
    for name, fn in strategies.items():
        v90, v180, worst, dep = score(days, eps, fn, args.total)
        print(f"{name:28s} {v90*100:+7.1f}% {v180*100:+8.1f}% {worst*100:+8.1f}% "
              f"{dep*args.total:11,.0f} {(1-dep)*args.total:9,.0f} "
              f"{(1+v180)*args.total:11,.0f}")

    print("\nStep-size comparison (5 flat tranches):")
    print(f"{'step':>6s} {'med+90d':>8s} {'med+180d':>9s} {'worst180':>9s} {'deployed':>9s}")
    for step in [0.05, 0.075, 0.10, 0.12, 0.125, 0.15]:
        v90, v180, worst, dep = score(days, eps,
            lambda i0, s=step: ladder(days, i0, s, 5, 1.0, args.total), args.total)
        print(f"{step*100:5.1f}% {v90*100:+7.1f}% {v180*100:+8.1f}% {worst*100:+8.1f}% {dep*100:8.0f}%")

    if args.cost_basis:
        print("\nCost-basis level ladders (equal tranches, fill on touch):")
        for name, fn in [
            ("STH / realized / LTH (3 tranches)",
             lambda i0: cost_basis_ladder(days, i0, args.total)),
            ("MVRV bands 1.0/0.9/0.8/0.7 (4 tranches)",
             lambda i0: mvrv_ladder(days, i0, args.total)),
        ]:
            v90, v180, worst, dep = score(days, eps, fn, args.total)
            entries = []
            for i0 in eps:
                btc, spent = fn(i0)
                if btc:
                    entries.append((spent / btc) / closes[i0] - 1)
            print(f"{name:38s} {v90*100:+7.1f}% {v180*100:+8.1f}% {worst*100:+8.1f}% "
                  f"deployed ${dep*args.total:,.0f} cash ${(1-dep)*args.total:,.0f} "
                  f"value180 ${(1+v180)*args.total:,.0f}  "
                  f"avg entry vs start {st.median(entries)*100:+.1f}%")

    if args.sweep:
        results = []
        for step in [0.05, 0.075, 0.10, 0.125, 0.15]:
            for n in [3, 4, 5, 6]:
                for g in [0.8, 1.0, 1.25, 1.5]:
                    r = score(days, eps,
                              lambda i0, s=step, n=n, g=g: ladder(days, i0, s, n, g, args.total),
                              args.total)
                    results.append((r, f"ladder step{step:.1%} n{n} growth{g}"))
        for w in [3, 5, 8, 10, 15, 20, 26]:
            results.append((score(days, eps, lambda i0, w=w: dca(days, i0, w, args.total),
                                  args.total), f"dca {w}w"))
        results.sort(key=lambda x: x[0][1], reverse=True)
        print("\nSweep top 10 by median +180d:")
        for (v90, v180, worst, dep), name in results[:10]:
            print(f"{name:28s} {v90*100:+7.1f}% {v180*100:+8.1f}% {worst*100:+8.1f}% {dep*100:8.0f}%")

    if args.csv:
        with open(args.csv, "w", newline="") as f:
            wr = csv.writer(f)
            wr.writerow(["episode_start", "start_close", "ep_low_180d"] +
                        [f"{s}_{m}" for s in strategies
                         for m in ["deployed", "avg_entry", "val90_pct", "val180_pct"]])
            for i0 in eps:
                row = [days[i0][0], round(closes[i0]), round(min(lows[i0:i0 + 180]))]
                for fn in strategies.values():
                    btc, spent = fn(i0)
                    row += [round(spent), round(spent / btc) if btc else "",
                            f"{((btc*closes[i0+90]+args.total-spent)/args.total-1)*100:.1f}",
                            f"{((btc*closes[i0+180]+args.total-spent)/args.total-1)*100:.1f}"]
                wr.writerow(row)
        print(f"\nwrote {args.csv}")




# --- cost-basis level ladders (appended; run via --cost-basis) ---
def _cost_series():
    """Daily realized price + MVRV (CoinMetrics) and LTH/STH realized
    (Bitview, label date = true date + 2d). Returns dict date -> dict."""
    import datetime as _dt
    from common import _get_json, _cached

    def load_cm():
        d = _get_json("https://community-api.coinmetrics.io/v4/timeseries/"
                      "asset-metrics?assets=btc&metrics=CapMVRVCur,"
                      "CapMrktCurUSD,SplyCur&frequency=1d&page_size=10000")
        return d["data"]
    out = {}
    for row in _cached("coinmetrics_btc.json", load_cm):
        try:
            mvrv = float(row["CapMVRVCur"]); mcap = float(row["CapMrktCurUSD"])
            sply = float(row["SplyCur"])
        except (KeyError, TypeError, ValueError):
            continue
        date = _dt.date.fromisoformat(row["time"][:10])
        out[date] = dict(mvrv=mvrv, realized=(mcap / mvrv) / sply)
    genesis = _dt.date(2009, 1, 3)
    for name, key in [("lth_realized_price", "lth"), ("sth_realized_price", "sth")]:
        j = _cached(f"bitview_{key}.json",
                    lambda n=name: _get_json(f"https://bitview.space/api/series/{n}/day1"))
        for i, v in enumerate(j["data"]):
            if v:
                date = genesis + _dt.timedelta(days=i - 2)
                out.setdefault(date, {})[key] = v
    return out


def cost_basis_ladder(days, i0, total, levels=("sth", "realized", "lth")):
    """Equal tranches filled when the daily low touches each cost-basis
    level (level value of that day; levels move). Fill price = level."""
    series = _cost_series()
    amt = total / len(levels)
    btc = spent = 0.0
    for key in levels:
        for i in range(i0, i0 + 180):
            row = series.get(days[i][0]) or {}
            lvl = row.get(key)
            if lvl and days[i][2] <= lvl:
                btc += amt / min(lvl, days[i][3])
                spent += amt
                break
    return btc, spent


def mvrv_ladder(days, i0, total, bands=(1.0, 0.9, 0.8, 0.7)):
    """Equal tranches filled at the close on the first day MVRV <= band."""
    series = _cost_series()
    amt = total / len(bands)
    btc = spent = 0.0
    for band in bands:
        for i in range(i0, i0 + 180):
            row = series.get(days[i][0]) or {}
            if row.get("mvrv") is not None and row["mvrv"] <= band:
                btc += amt / days[i][3]
                spent += amt
                break
    return btc, spent

if __name__ == "__main__":
    main()
