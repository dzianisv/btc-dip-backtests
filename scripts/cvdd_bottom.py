#!/usr/bin/env python3
"""
Round 30: Bitcoin CVDD (Willy Woo's Cumulative Value-Days Destroyed) as a BUY signal.

Question (Den, Dec 9 2026): CVDD is the "bottom signal" line on the Glassnode-style
chart: price touched it in 2015, late 2018, late 2022 and now. Can a touch of CVDD,
or a zone near it, be used as a buy signal? Tested exactly like rounds 1-29:
first-crossing events, 4-week dedup, base-rate control, pre/post-2023 split,
n always printed, Den's bar = 75% hit rate with n>=20, holding out of sample.

CVDD = sum(coin-days-destroyed x price) / (market age in days x 6,000,000)
(Willy Woo, "Experiments on Cumulative Destruction", 2019). It never falls.

Data (keyless, cached in ~/.cache/btc-cvdd/):
  * CVDD and USD daily close: Bitview (bitview.space, CC BY 4.0) series `cvdd` and
    `price_close`, index day1. Computed from every block's coin days destroyed
    from genesis. day1 index i = UTC date 2009-01-01 + i (checked below against
    Binance daily returns: correlation 0.94 at that alignment, ~0 at every other).
  * Cross-check price: Binance BTCUSDT daily klines (data-api.binance.vision).
  * Cross-check CVDD: BGeometrics free API (bitcoin-data.com) only covers the last
    4 years and uses a different scale (~1/3 of Woo's CVDD), so it is a shape
    check only, never an input. Skipped silently if its free quota is used up.

Rules (pre-registered before any result was looked at):
  * Weekly bars, Sunday UTC close (W-SUN). Incomplete final week dropped.
  * Event = first week a rule is true after being false; any event within
    4 weeks of a kept event is dropped.
  * Forward return at 4, 8, 12, 26, 52 weeks from the Sunday close. Hit = up.
    Worst drawdown = lowest DAILY close in the next h weeks vs the entry close.
  * Base rate = hit rate of ALL weeks in the same window (start of the rule's
    validity .. last week with a full h-week forward window).
  * p = exact one-sided binomial: P(>= k hits of n | base rate). Events are
    >4 weeks apart but h-week windows still overlap, so p is optimistic.
  * Holdout: events before 2023-01-01 (in-sample) vs 2023-01-01 on (OOS).
  * Bar: n>=20 at that horizon, hit >=75%, and the OOS half also >=75%.
  * Sample starts 2013-01-01 (CVDD needs ~1.5 years after the first price to
    settle); percentile rules need 104 prior weeks of ratio history.

Signals (8 event rules, no more were run):
  T0   close <= CVDD                                  (touch)
  Z10  close <= 1.10 x CVDD                           (zone entry)
  Z20  close <= 1.20 x CVDD
  Z30  close <= 1.30 x CVDD
  P05  price/CVDD <= its expanding 5th percentile     (prior weeks only)
  P10  price/CVDD <= its expanding 10th percentile
  Z10W Z10 and weekly close > 10-week MA              (Weinstein timing confirm)
  Z30W Z30 and weekly close > 10-week MA

Educational analysis only - not financial advice.
Run from repo root:  python3 scripts/cvdd_bottom.py | tee data/cvdd_summary.txt
Needs numpy and pandas. Writes data/cvdd_events.json.
"""
import datetime as dt
import json
import math
import os
import time
import urllib.request

import numpy as np
import pandas as pd

UA = {"User-Agent": "Mozilla/5.0 (btc-cvdd backtest)"}
CACHE = os.path.expanduser("~/.cache/btc-cvdd")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "cvdd_events.json")
HORIZONS = (4, 8, 12, 26, 52)
DEDUP = 4
SPLIT = pd.Timestamp("2023-01-01")
SAMPLE_START = pd.Timestamp("2013-01-01")
PCT_MIN = 104          # weeks of ratio history before the percentile rules arm
BAR_HIT, BAR_N = 0.75, 20
GENESIS_IDX0 = pd.Timestamp("2009-01-01")   # Bitview day1 index 0


# ------------------------------------------------------------------ data
def _get(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=90) as r:
        return json.loads(r.read())


def _cached(name, loader, ttl_h=6):
    os.makedirs(CACHE, exist_ok=True)
    p = os.path.join(CACHE, name)
    if os.path.exists(p) and time.time() - os.path.getmtime(p) < ttl_h * 3600:
        return json.load(open(p))
    try:
        d = loader()
    except Exception as e:
        if os.path.exists(p):
            print(f"  [warn] {name} fetch failed ({e}); using stale cache")
            return json.load(open(p))
        raise
    json.dump(d, open(p, "w"))
    return d


def bitview(series):
    d = _cached(f"bitview_{series}.json",
                lambda: _get(f"https://bitview.space/api/series/{series}/day1"))
    s = pd.Series(d["data"], dtype="float64")
    s.index = GENESIS_IDX0 + pd.to_timedelta(d["start"] + np.arange(len(s)), unit="D")
    return s


def binance_daily():
    def load():
        rows, start = [], 1501545600000
        while True:
            b = _get("https://data-api.binance.vision/api/v3/klines?symbol=BTCUSDT"
                     f"&interval=1d&limit=1000&startTime={start}")
            if not b:
                break
            rows += [[r[0], r[4]] for r in b]
            start = b[-1][0] + 86400000
            if len(b) < 1000:
                break
        return rows
    rows = _cached("binance_daily.json", load)
    return pd.Series({pd.Timestamp(r[0], unit="ms"): float(r[1]) for r in rows})


def bgeometrics_cvdd():
    """Shape cross-check only (free tier = last 4y, different scale). None if unavailable."""
    try:
        d = _cached("bgeo_cvdd_4y.json", lambda: _get("https://bitcoin-data.com/v1/cvdd"), ttl_h=24 * 30)
        return pd.Series({pd.Timestamp(r["d"]): float(r["cvdd"]) for r in d})
    except Exception as e:
        print(f"  [skip] BGeometrics cross-check unavailable ({e})")
        return None


# ------------------------------------------------------------------ stats
def binom_sf(k, n, p):
    """P(X >= k), X ~ Binomial(n, p), exact."""
    if n == 0:
        return float("nan")
    return float(sum(math.comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(k, n + 1)))


def dedup(b, gap=DEDUP):
    out, last = [], -10**9
    for i, v in enumerate(b.values):
        keep = bool(v) and i - last > gap
        if keep:
            last = i
        out.append(keep)
    return pd.Series(out, index=b.index)


def first_cross(cond):
    c = cond.fillna(False).astype(bool)
    return c & ~c.shift(1, fill_value=False)


# ------------------------------------------------------------------ frames
def weekly_frame(px, cvdd):
    """Sunday-close weekly frame with ratio, MA10, forward returns and drawdowns."""
    d = pd.DataFrame({"px": px, "cvdd": cvdd}).dropna()
    d = d[(d.px > 0) & (d.cvdd > 0)]
    d["ratio"] = d.px / d.cvdd
    wk = d.resample("W-SUN").last().dropna()
    if wk.index[-1] > d.index[-1]:                 # incomplete final week
        wk = wk.iloc[:-1]
    df = wk.copy()
    df["ma10"] = df.px.rolling(10).mean()
    for h in HORIZONS:
        df[f"f{h}"] = df.px.shift(-h) / df.px - 1
    # worst daily close in the next h weeks vs the entry close
    dpx = d.px
    pos = dpx.index.get_indexer(df.index)
    arr = dpx.values
    for h in HORIZONS:
        mae = np.full(len(df), np.nan)
        for i, p in enumerate(pos):
            end = p + 7 * h
            if end < len(arr):                      # full window needed
                mae[i] = arr[p + 1:end + 1].min() / arr[p] - 1
        df[f"dd{h}"] = mae
    return df, d


def pct_threshold(ratio, q):
    """Expanding q-quantile of ratio over PRIOR weeks only."""
    return ratio.shift(1).expanding(PCT_MIN).quantile(q)


def build_rules(df):
    r = df.ratio
    up = df.px > df.ma10
    rules = {
        "T0   close <= CVDD (touch)": r <= 1.0,
        "Z10  close <= 1.10 x CVDD": r <= 1.10,
        "Z20  close <= 1.20 x CVDD": r <= 1.20,
        "Z30  close <= 1.30 x CVDD": r <= 1.30,
        "P05  ratio <= expanding 5th pct": r <= pct_threshold(r, 0.05),
        "P10  ratio <= expanding 10th pct": r <= pct_threshold(r, 0.10),
        "Z10W Z10 and close > 10w MA": (r <= 1.10) & up,
        "Z30W Z30 and close > 10w MA": (r <= 1.30) & up,
    }
    valid = {k: pd.Series(True, index=df.index) for k in rules}
    pv = r.shift(1).expanding(PCT_MIN).count() >= PCT_MIN
    for k in rules:
        if k.startswith("P"):
            valid[k] = pv
        if k.startswith(("Z10W", "Z30W")):
            valid[k] = df.ma10.notna()
    return rules, valid


# ------------------------------------------------------------------ scoring
def cell(sub, h, base_p):
    x = sub[f"f{h}"].dropna()
    n = len(x)
    k = int((x > 0).sum())
    dd = sub[f"dd{h}"].dropna()
    return {"n": n, "k": k, "hit": (k / n if n else None), "base": base_p,
            "median": (float(x.median()) if n else None),
            "mean": (float(x.mean()) if n else None),
            "dd_median": (float(dd.median()) if len(dd) else None),
            "dd_worst": (float(dd.min()) if len(dd) else None),
            "p": (binom_sf(k, n, base_p) if n else None)}


def score(name, ev, df, valid):
    rows = {}
    win = df[valid & (df.index >= SAMPLE_START)]
    for h in HORIZONS:
        allw = win[f"f{h}"].dropna()
        base_p = float((allw > 0).mean())
        e = ev[ev.index.isin(win.index)]
        full = cell(e, h, base_p)
        pre = cell(e[e.index < SPLIT], h, base_p)
        post = cell(e[e.index >= SPLIT], h, base_p)
        full["pre"], full["post"] = pre, post
        full["base_n"] = len(allw)
        # supplementary: every week the rule is true (clustered, not independent)
        full["state_weeks"] = None
        full["bar"] = bool(full["n"] >= BAR_N and full["hit"] >= BAR_HIT
                           and post["n"] > 0 and post["hit"] >= BAR_HIT)
        rows[h] = full
    return rows


def fmt_pct(x, d=0):
    return "  n/a" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x*100:+.{d}f}%"


def fmt_hit(c):
    return "   -   " if c["n"] == 0 else f"{c['hit']*100:3.0f}% ({c['k']:>2}/{c['n']:<2})"


# ------------------------------------------------------------------ main
def main():
    print("Round 30 - CVDD as a buy signal. Run", dt.datetime.now().strftime("%Y-%m-%d %H:%M"), "local\n")
    cv = bitview("cvdd").replace(0, np.nan)
    px_bv = bitview("price_close").replace(0, np.nan)
    bn = binance_daily()
    today = pd.Timestamp(dt.datetime.now(dt.timezone.utc).date())
    cv, px_bv, bn = cv[cv.index < today].dropna(), px_bv[px_bv.index < today].dropna(), bn[bn.index < today]

    # ---- verification
    print("== Data checks")
    print(f"  Bitview CVDD {cv.index[0].date()}..{cv.index[-1].date()} ({len(cv)} days), "
          f"price_close {px_bv.index[0].date()}..{px_bv.index[-1].date()}")
    best = {}
    for off in (-2, -1, 0, 1, 2):
        s = px_bv.copy()
        s.index = s.index + pd.Timedelta(days=off)
        j = pd.concat([np.log(bn).diff(), np.log(s).diff()], axis=1, sort=True).dropna()
        best[off] = j.corr().iloc[0, 1]
    print("  Daily-return correlation vs Binance when shifting Bitview dates by -2..+2 days: " +
          ", ".join(f"{k:+d}d {v:.3f}" for k, v in best.items()))
    assert max(best, key=best.get) == 0, "date alignment check failed"
    both = pd.concat([bn, px_bv], axis=1, sort=True).dropna()
    print(f"  Bitview vs Binance close, median abs diff {((both.iloc[:,1]/both.iloc[:,0]-1).abs().median()):.2%} "
          f"({len(both)} days) -> Bitview price used for everything (same price Bitview's CVDD uses).")
    bg = bgeometrics_cvdd()
    if bg is not None:
        j = pd.concat([cv, bg], axis=1, sort=True).dropna()
        c = np.log(j).diff().dropna().corr().iloc[0, 1]
        print(f"  BGeometrics free CVDD ({bg.index[0].date()}..{bg.index[-1].date()}): scale is "
              f"{(j.iloc[:,1]/j.iloc[:,0]).iloc[-1]:.2f}x Woo's CVDD at the end (not used), log-change corr {c:.2f}.")
    ratio_d = (px_bv / cv).dropna()
    print("  Closest approach of the daily close to CVDD around each cycle low (price / CVDD):")
    for lbl, a, b in (("2011-12 low   ", "2011-09-01", "2012-03-01"), ("2015-01 low   ", "2014-10-01", "2015-06-01"),
                      ("2018-12 low   ", "2018-09-01", "2019-03-01"), ("2022-11 low   ", "2022-09-01", "2023-03-01"),
                      ("2025-26 cycle ", "2025-10-06", str(ratio_d.index[-1].date()))):
        w = ratio_d[a:b]
        print(f"    {lbl} min {w.min():.3f} on {w.idxmin().date()}  (price ${px_bv[w.idxmin()]:,.0f}, CVDD ${cv[w.idxmin()]:,.0f})")
    below = ratio_d[ratio_d <= 1.0]
    print(f"  Daily closes at or below CVDD, all history: {len(below)} days"
          + (f", first {below.index[0].date()}, last {below.index[-1].date()}" if len(below) else "")
          + (" -> episodes: " + ", ".join(f"{a.date()}..{b.date()}" for a, b in _episodes(below.index)) if len(below) else ""))

    # ---- weekly frame and events
    df, d = weekly_frame(px_bv, cv)
    rules, valid = build_rules(df)
    print(f"\n== Sample: weekly Sunday closes {df.index[df.index>=SAMPLE_START][0].date()}..{df.index[-1].date()} "
          f"({(df.index>=SAMPLE_START).sum()} weeks); split {SPLIT.date()}")
    results, events_json = {}, {}
    for name, cond in rules.items():
        cond = cond & valid[name]
        ev_mask = dedup(first_cross(cond))
        ev = df[ev_mask & (df.index >= SAMPLE_START)]
        results[name] = score(name, ev, df, valid[name])
        for h in HORIZONS:        # supplementary: all weeks in the state
            sub = df[cond & (df.index >= SAMPLE_START)]
            x = sub[f"f{h}"].dropna()
            results[name][h]["state_weeks"] = {"n": len(x), "hit": float((x > 0).mean()) if len(x) else None}
        events_json[name] = {
            "n_events": int(len(ev)),
            "weeks_in_state": int((cond & (df.index >= SAMPLE_START)).sum()),
            "events": [{"date": str(i.date()), "close": float(r.px), "cvdd": float(r.cvdd), "ratio": float(r.ratio),
                        **{f"f{h}": (None if np.isnan(r[f"f{h}"]) else float(r[f"f{h}"])) for h in HORIZONS},
                        **{f"dd{h}": (None if np.isnan(r[f"dd{h}"]) else float(r[f"dd{h}"])) for h in HORIZONS}}
                       for i, r in ev.iterrows()],
            "results": {str(h): results[name][h] for h in HORIZONS}}

    # ---- tables
    print("\n== Results per signal (events = first week the rule turns true, 4-week dedup)")
    print("   hit = % of events up at +h weeks (k/n); base = share of ALL weeks up; p = exact binomial vs base (one-sided)\n")
    for name in rules:
        e = events_json[name]
        print(f"{name}   events {e['n_events']}  (weeks in state {e['weeks_in_state']})")
        print("   h   n   hit(k/n)       base   median    DDmed  DDworst    p       | pre-2023 hit(n)   post-2023 hit(n)  | all-weeks-in-state hit")
        for h in HORIZONS:
            c = results[name][h]
            if c["n"] == 0:
                print(f"  {h:>2}w  0   no events"); continue
            stw = c["state_weeks"]
            print(f"  {h:>2}w {c['n']:>3}  {fmt_hit(c)}  {c['base']*100:4.0f}%  {fmt_pct(c['median'],1):>7}  "
                  f"{fmt_pct(c['dd_median']):>6}  {fmt_pct(c['dd_worst']):>6}  {c['p']:.3f}   | "
                  f"{fmt_hit(c['pre'])}  {fmt_hit(c['post'])}  | {stw['hit']*100:.0f}% of {stw['n']}"
                  + ("   <== CLEARS BAR" if c["bar"] else ""))
        print()
    print("== Event dates and outcomes (first 3 rules shown in full; every rule is in data/cvdd_events.json)")
    for name in list(rules)[:2] + ["Z20  close <= 1.20 x CVDD", "Z30W Z30 and close > 10w MA"]:
        print(name)
        for r in events_json[name]["events"]:
            print(f"   {r['date']}  close ${r['close']:>8,.0f}  CVDD ${r['cvdd']:>7,.0f}  ratio {r['ratio']:.2f}  "
                  + "  ".join(f"{h}w {fmt_pct(r[f'f{h}'])}" for h in HORIZONS))
        print()

    # ---- bar verdict and multiple testing
    cells = [(n, h, results[n][h]) for n in rules for h in HORIZONS if results[n][h]["n"] > 0]
    passed = [(n, h) for n, h, c in cells if c["bar"]]
    small_p = [(n, h) for n, h, c in cells if c["p"] is not None and c["p"] < 0.05]
    print("== Verdict vs Den's bar (hit >=75%, n>=20, OOS half also >=75%)")
    print("  Clears the bar:", passed if passed else "NONE")
    best_n20 = sorted([(c["hit"], n, h, c["n"]) for n, h, c in cells if c["n"] >= BAR_N], reverse=True)[:3]
    print("  Best cells with n>=20:", [f"{n.split()[0]} +{h}w {hit:.0%} (n={nn})" for hit, n, h, nn in best_n20] or "none (no rule reaches n=20)")
    maxn = max(c["n"] for _, _, c in cells)
    print(f"  Largest n at any horizon: {maxn}")
    print(f"  Variants tried: {len(rules)} event rules x {len(HORIZONS)} horizons = {len(cells)} scored cells "
          f"(plus pre/post splits). Expect ~{0.05*len(cells):.1f} cells with p<0.05 by chance; found {len(small_p)}: "
          f"{[(n.split()[0], h) for n, h in small_p]}. Bonferroni threshold p<{0.05/len(cells):.4f}.")
    print("  The rules overlap heavily (T0 is inside Z10 inside Z20 inside Z30; P05/P10 are the same weeks), so they are "
          "not independent tests, and the same 3-4 cycle lows drive every event.")

    # ---- current state
    last_d = ratio_d.index[-1]
    lw = df.iloc[-1]
    print(f"\n== Current state")
    print(f"  Latest full UTC day {last_d.date()}: BTC ${px_bv[last_d]:,.0f}, CVDD ${cv[last_d]:,.0f}, price/CVDD {ratio_d[last_d]:.3f} "
          f"({(ratio_d[last_d]-1):+.1%} vs CVDD)")
    print(f"  Last weekly Sunday close {df.index[-1].date()}: BTC ${lw.px:,.0f}, CVDD ${lw.cvdd:,.0f}, ratio {lw.ratio:.3f}, "
          f"10w MA ${lw.ma10:,.0f} -> close {'above' if lw.px > lw.ma10 else 'below'} 10w MA")
    st = {}
    for name, cond in rules.items():
        c = cond & valid[name]
        ev_mask = dedup(first_cross(c))
        wk_on = bool(c.iloc[-1])
        last_ev = df.index[ev_mask][-1].date() if ev_mask.any() else None
        st[name] = {"true_at_last_weekly_close": wk_on, "event_this_week": bool(ev_mask.iloc[-1]),
                    "last_event": str(last_ev) if last_ev else None}
        print(f"   {name:<36} true now: {'YES' if wk_on else 'no ':<3}  event this week: {'YES' if ev_mask.iloc[-1] else 'no '}  last event: {last_ev}")
    pct = pct_threshold(df.ratio, 0.05).iloc[-1], pct_threshold(df.ratio, 0.10).iloc[-1]
    print(f"  Expanding ratio percentile thresholds now: 5th {pct[0]:.2f}, 10th {pct[1]:.2f}")
    cur_start = ratio_d[ratio_d <= 1.0].index[0] if (ratio_d <= 1.0).any() else last_d
    print(f"  Lowest daily ratio ever: {ratio_d.min():.3f} on {ratio_d.idxmin().date()}; lowest before the first close "
          f"below CVDD ({cur_start.date()}): {ratio_d[:cur_start - pd.Timedelta(days=1)][ratio_d.index[:len(ratio_d[:cur_start - pd.Timedelta(days=1)])] >= pd.Timestamp('2013-01-01')].min():.3f}"
          if (ratio_d <= 1.0).any() else "  No close at or below CVDD yet.")

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump({"generated": dt.datetime.now().isoformat(timespec="minutes"),
               "source": "Bitview (bitview.space) series cvdd, price_close, day1; CC BY 4.0",
               "rules": events_json, "current": {"last_day": str(last_d.date()), "price": float(px_bv[last_d]),
               "cvdd": float(cv[last_d]), "ratio": float(ratio_d[last_d]), "weekly_close_date": str(df.index[-1].date()),
               "weekly_ratio": float(lw.ratio), "state": st},
               "bar": {"hit": BAR_HIT, "n": BAR_N, "cleared": [[n, h] for n, h in passed]},
               "variants": len(rules), "cells": len(cells)},
              open(OUT, "w"), indent=1, default=float)


def _episodes(idx, gap=3):
    out, a, p = [], None, None
    for t in idx:
        if a is None:
            a = p = t
        elif (t - p).days > gap:
            out.append((a, p)); a = p = t
        else:
            p = t
    if a is not None:
        out.append((a, p))
    return out


if __name__ == "__main__":
    main()
