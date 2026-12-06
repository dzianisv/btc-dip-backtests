#!/usr/bin/env python3
"""Brute-force signal combinations with overfit guards (round 23).

User (Dec 7 2026): "Try to brute force all the combinations to find the
good signal set". Searching thousands of combos on the same history will
always surface lucky ones, so the guards are the point:

- Rank on TRAIN 2017-2022 only. HOLDOUT 2023-2026 is reported for the
  top 20 and never used for ranking.
- Candidate needs train n>=20, holdout n>=10.
- "Good" only if train >=65% AND holdout >=60% AND Bitstamp confirms
  within 10pp (same feature dates, Bitstamp price outcome).
- Total combos tested and expected false positives reported; binomial
  p-values vs the gate base rate with Benjamini-Hochberg note.
- Stability: loc 0.60/0.67/0.75 and RSI 30/35/40 neighbours of top
  combos must not collapse.

Universe: daily close in knife gate (common.gate_flags). Outcome:
no low below episode low (lowest low prior 28d incl signal day) in next
28d AND close higher at +30d. Dedup: first fire, skip 28d.
Missed: entry vs lowest close prior 28d. Adverse: min close next 28d.

Features are all asof signal-day close. Availability: price/zone features
from 2017 (Binance) / 2014 (Bitstamp); Coinbase premium from 2020-01,
Binance perp funding from 2020-01 -- before that those features are
False, so combos using them effectively train on 2020-2022. Stated in
the report, not hidden.

Usage: python3 scripts/brute_force.py
"""
import datetime
import itertools
import math
import os
import statistics as st
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import CACHE, gate_flags, weekly_bars
from daily_turn import load_ohlc

HOUR = 3600


# ---------------------------------------------------------------- features
def rsi_series(c, n=14):
    out = [None] * len(c)
    gains, losses = [], []
    for i in range(1, len(c)):
        d = c[i] - c[i - 1]
        gains.append(max(d, 0.0))
        losses.append(max(-d, 0.0))
        if i >= n:
            g = sum(gains[-n:]) / n
            l = sum(losses[-n:]) / n
            out[i] = 100.0 if l == 0 else 100 - 100 / (1 + g / l)
    return out


def macd_series(c, fast=12, slow=26, sig=9):
    def ema(vals, n):
        k = 2 / (n + 1)
        out, e = [], vals[0]
        for v in vals:
            e = v * k + e * (1 - k)
            out.append(e)
        return out
    ef, es = ema(c, fast), ema(c, slow)
    line = [a - b for a, b in zip(ef, es)]
    signal = ema(line, sig)
    hist = [a - b for a, b in zip(line, signal)]
    return line, signal, hist


def zone_components(days):
    """Per-day dict of value-zone components (asof, 10d lookback)."""
    from interest import coinmetrics, bitview_supply_in_profit
    cm, iss = {}, []
    for row in coinmetrics():
        date = datetime.date.fromisoformat(row["time"][:10])
        try:
            mvrv = float(row["CapMVRVCur"]); mcap = float(row["CapMrktCurUSD"])
            sply = float(row["SplyCur"]); iu = float(row["IssTotUSD"])
        except (KeyError, TypeError, ValueError):
            continue
        iss.append((date, iu))
        cm[date] = dict(mvrv=mvrv, sply=sply, realized=(mcap / mvrv) / sply)
    iss.sort()
    iv = [v for _, v in iss]
    puell = {}
    for i, (d, _) in enumerate(iss):
        if i >= 364:
            puell[d] = iv[i] / (sum(iv[i - 364:i + 1]) / 365)
    sip = bitview_supply_in_profit()

    def asof(t, date):
        for _ in range(10):
            if date in t:
                return t[date]
            date -= datetime.timedelta(days=1)
        return None

    out = []
    for d in days:
        row, p, s = asof(cm, d[0]), asof(puell, d[0]), asof(sip, d[0])
        comp = dict(mvrv_lt1=False, below_realized=False, puell_lt05=False,
                    sip_lt55=False, zone=False)
        checks = []
        if row:
            comp["mvrv_lt1"] = row["mvrv"] < 1.0
            comp["below_realized"] = d[4] < row["realized"]
            checks += [row["mvrv"] < 1.0, d[4] <= 1.10 * row["realized"]]
        if p is not None:
            comp["puell_lt05"] = p < 0.5
            checks.append(p < 0.5)
        if s is not None and row:
            comp["sip_lt55"] = s / row["sply"] < 0.55
            checks.append(s / row["sply"] < 0.55)
        comp["zone"] = len(checks) >= 2 and sum(checks) >= 2
        out.append(comp)
    return out


def external_by_date():
    """Volume / premium / funding features keyed by UTC date.

    Computed once from Binance hourly + Coinbase hourly + Binance perp
    funding; applied by date to both Binance and Bitstamp day lists.
    """
    from premium_volume import load_binance_hourly, load_coinbase_hourly
    from funding import load_funding
    cache = Path(CACHE)
    start = int(datetime.datetime(2017, 8, 1, tzinfo=datetime.timezone.utc).timestamp())
    hourly = load_binance_hourly(cache, start)
    coinbase = load_coinbase_hourly(
        cache, int(datetime.datetime(2020, 1, 1, tzinfo=datetime.timezone.utc).timestamp()))
    funding = load_funding(cache)

    vol_spike_day, daily_taker = set(), {}
    taker = [r[6] for r in hourly]
    for idx, r in enumerate(hourly):
        date = datetime.datetime.fromtimestamp(r[0], datetime.timezone.utc).date()
        daily_taker[date] = daily_taker.get(date, 0.0) + r[6]
        if idx >= 24:
            mean24 = sum(taker[idx - 24:idx]) / 24
            if mean24 > 0 and r[6] > 2 * mean24 and r[4] > r[1]:
                vol_spike_day.add(date)
    dates_sorted = sorted(daily_taker)
    vol_day15 = set()
    for j, date in enumerate(dates_sorted):
        if j >= 30:
            mean30 = sum(daily_taker[d] for d in dates_sorted[j - 30:j]) / 30
            if mean30 > 0 and daily_taker[date] > 1.5 * mean30:
                vol_day15.add(date)

    prem_by_day, streak24_day = {}, set()
    streak = 0
    binance_close = {r[0]: r[4] for r in hourly}
    for ts in sorted(coinbase):
        if ts not in binance_close or binance_close[ts] <= 0:
            streak = 0
            continue
        prem = coinbase[ts] / binance_close[ts] - 1
        date = datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).date()
        prem_by_day.setdefault(date, []).append(prem)
        streak = streak + 1 if prem > 0 else 0
        if streak >= 24:
            streak24_day.add(date)
    prem_pos_day = {d for d, v in prem_by_day.items() if sum(v) / len(v) > 0}
    prem_neg_day = {d for d, v in prem_by_day.items() if sum(v) / len(v) <= 0}

    cross_ts, neg_run = [], 0
    for ts, rate in funding:
        if rate < 0:
            neg_run += 1
        else:
            if neg_run >= 3:
                cross_ts.append(ts)
            neg_run = 0
    funding_by_day = {}
    fi = 0
    for date in dates_sorted:
        day_end = int(datetime.datetime(
            date.year, date.month, date.day,
            tzinfo=datetime.timezone.utc).timestamp()) + 86400
        while fi < len(funding) and funding[fi][0] < day_end:
            fi += 1
        last = funding[fi - 1] if fi > 0 else None
        cross48 = any(day_end - 48 * HOUR <= ts < day_end for ts in cross_ts)
        funding_by_day[date] = dict(
            funding_neg=bool(last and last[1] < 0), funding_cross48=cross48)
    return dict(vol_spike_day=vol_spike_day, vol_day15=vol_day15,
                prem_pos_day=prem_pos_day, prem_neg_day=prem_neg_day,
                streak24_day=streak24_day, funding_by_day=funding_by_day)


def build_features(days, ext):
    o = [d[1] for d in days]; h = [d[2] for d in days]
    lo = [d[3] for d in days]; c = [d[4] for d in days]
    loc = [(c[i] - lo[i]) / (h[i] - lo[i]) if h[i] > lo[i] else 0.5
           for i in range(len(days))]
    gate = gate_flags([(d[0], d[2], d[3], d[4]) for d in days])
    rsi = rsi_series(c)
    _, _, hist = macd_series(c)
    zone = zone_components(days)
    wk = weekly_bars([(d[0], d[2], d[3], d[4]) for d in days])
    knife_idx = [w["i"] for w in wk if w["run"] >= 1]
    knife_low = {w["i"]: w["lo"] for w in wk if w["run"] >= 1}
    depth, gate_run = [], []
    run = 0
    for i, cl in enumerate(c):
        mx = max(c[max(0, i - 363):i + 1])
        depth.append(cl / mx - 1)
        run = run + 1 if gate[i] else 0
        gate_run.append(run)

    F = {k: [False] * len(days) for k in [
        "loc67", "loc80", "loc60", "loc75", "prev_loc33", "green",
        "above_prev_high", "rsi30", "rsi35", "rsi40", "rsi_gt50",
        "rsi_cross30", "rsi_not_low", "macd_pos", "macd_rising",
        "macd_cross", "vol_spike", "vol_day15", "prem_pos", "prem_neg",
        "prem_streak24", "funding_cross48", "funding_neg", "zone",
        "depth30", "depth45", "below_realized", "mvrv_lt1",
        "puell_lt05", "sip_lt55", "duration6w", "early_low"]}
    for i in range(30, len(days)):
        date = days[i][0]
        F["loc67"][i] = loc[i] > 0.67
        F["loc80"][i] = loc[i] > 0.8
        F["loc60"][i] = loc[i] > 0.60
        F["loc75"][i] = loc[i] > 0.75
        F["prev_loc33"][i] = loc[i - 1] < 0.33
        F["green"][i] = c[i] > o[i]
        F["above_prev_high"][i] = c[i] > h[i - 1]
        if rsi[i] is not None:
            F["rsi30"][i] = rsi[i] < 30
            F["rsi35"][i] = rsi[i] < 35
            F["rsi40"][i] = rsi[i] < 40
            F["rsi_gt50"][i] = rsi[i] > 50
            F["rsi_not_low"][i] = rsi[i] >= 35
            F["rsi_cross30"][i] = (rsi[i - 1] is not None
                                   and rsi[i - 1] < 30 <= rsi[i])
        F["macd_pos"][i] = hist[i] > 0
        F["macd_rising"][i] = hist[i] > hist[i - 1]
        F["macd_cross"][i] = hist[i - 1] <= 0 < hist[i]
        F["vol_spike"][i] = date in ext["vol_spike_day"]
        F["vol_day15"][i] = date in ext["vol_day15"]
        F["prem_pos"][i] = date in ext["prem_pos_day"]
        F["prem_neg"][i] = date in ext["prem_neg_day"]
        F["prem_streak24"][i] = date in ext["streak24_day"]
        fb = ext["funding_by_day"].get(date, {})
        F["funding_cross48"][i] = bool(fb.get("funding_cross48"))
        F["funding_neg"][i] = bool(fb.get("funding_neg"))
        z = zone[i]
        F["zone"][i] = z["zone"]
        F["below_realized"][i] = z["below_realized"]
        F["mvrv_lt1"][i] = z["mvrv_lt1"]
        F["puell_lt05"][i] = z["puell_lt05"]
        F["sip_lt55"][i] = z["sip_lt55"]
        F["depth30"][i] = depth[i] <= -0.30
        F["depth45"][i] = depth[i] <= -0.45
        F["duration6w"][i] = gate_run[i] >= 42
        F["early_low"][i] = any(
            0 < i - k <= 14 and any(lo[j] < knife_low[k]
                                    for j in range(k + 1, i))
            for k in knife_idx)
    return F, gate


SEARCH_FEATURES = [
    "loc67", "loc80", "prev_loc33", "green", "above_prev_high",
    "rsi30", "rsi35", "rsi_gt50", "rsi_cross30", "rsi_not_low",
    "macd_pos", "macd_rising", "macd_cross", "vol_spike", "vol_day15",
    "prem_pos", "prem_neg", "prem_streak24", "funding_cross48",
    "funding_neg", "zone", "depth30", "depth45", "below_realized",
    "mvrv_lt1", "puell_lt05", "sip_lt55", "duration6w", "early_low"]


def outcomes(days):
    c = [d[4] for d in days]; lo = [d[3] for d in days]
    out = [None] * len(days)
    for i in range(len(days)):
        if i + 30 >= len(days):
            continue
        ep_low = min(lo[max(0, i - 27):i + 1])
        out[i] = dict(
            win=min(lo[i + 1:i + 29]) >= ep_low and c[i + 30] > c[i],
            r30=c[i + 30] / c[i] - 1,
            missed=c[i] / min(c[max(0, i - 27):i + 1]) - 1,
            adverse=min(c[i + 1:i + 29]) / c[i] - 1)
    return out


def score(idxs, out):
    """Dedup 28d (idxs ascending), return stats or None."""
    sig, last = [], -10 ** 9
    for i in idxs:
        if out[i] is not None and i - last > 28:
            sig.append(i)
            last = i
    if not sig:
        return None
    wins = sum(1 for i in sig if out[i]["win"])
    return dict(n=len(sig), wins=wins, conf=wins / len(sig),
                med30=st.median([out[i]["r30"] for i in sig]),
                missed=st.median([out[i]["missed"] for i in sig]),
                adverse=st.median([out[i]["adverse"] for i in sig]))


def binom_p(wins, n, p):
    """P(X >= wins) under Binomial(n, p)."""
    return sum(math.comb(n, k) * p ** k * (1 - p) ** (n - k)
               for k in range(wins, n + 1))


def main():
    ext = external_by_date()
    days = load_ohlc("binance")
    F, gate = build_features(days, ext)
    out = outcomes(days)
    gate_idx = [i for i in range(30, len(days)) if gate[i] and out[i]]
    train_idx = [i for i in gate_idx if days[i][0].year < 2023]
    hold_idx = [i for i in gate_idx if days[i][0].year >= 2023]
    # Base rate = win share over ALL gate days (not a dedup phase sample);
    # used only as the binomial null for p-values.
    base_train = dict(conf=sum(1 for i in train_idx if out[i]["win"])
                      / len(train_idx))
    base_hold = dict(conf=sum(1 for i in hold_idx if out[i]["win"])
                     / len(hold_idx))
    print(f"binance {days[0][0]}..{days[-1][0]} gate days train={len(train_idx)} "
          f"holdout={len(hold_idx)}")
    print(f"base win rate (all gate days): train {base_train['conf']:.1%} "
          f"holdout {base_hold['conf']:.1%}")

    combos = (list(itertools.combinations(SEARCH_FEATURES, 2))
              + list(itertools.combinations(SEARCH_FEATURES, 3)))
    print(f"combos tested: {len(combos)} "
          f"({len(SEARCH_FEATURES)} features, 2- and 3-feature AND)")
    results = []
    for combo in combos:
        cols = [F[name] for name in combo]
        fires = [i for i in train_idx if all(col[i] for col in cols)]
        s = score(fires, out)
        if s and s["n"] >= 20:
            s["combo"] = combo
            s["p"] = binom_p(s["wins"], s["n"], base_train["conf"])
            results.append(s)
    print(f"combos with train n>=20: {len(results)}")
    print(f"expected false positives at p<0.05 under null: "
          f"{len(results) * 0.05:.0f}; observed p<0.05: "
          f"{sum(1 for r in results if r['p'] < 0.05)}; "
          f"Bonferroni alpha: {0.05 / max(len(results),1):.2e}")
    # Benjamini-Hochberg q-values
    ranked = sorted(results, key=lambda r: r["p"])
    m = len(ranked)
    for rank, r in enumerate(ranked, 1):
        r["q"] = min(1.0, r["p"] * m / rank)
    for j in range(m - 2, -1, -1):
        ranked[j]["q"] = min(ranked[j]["q"], ranked[j + 1]["q"])
    print(f"combos BH q<0.05: {sum(1 for r in results if r['q'] < 0.05)}")

    top = sorted(results, key=lambda r: (-r["conf"], -r["n"]))[:20]

    # Bitstamp confirmation for finalists
    bdays = load_ohlc("bitstamp")
    bF, bgate = build_features(bdays, ext)
    bout = outcomes(bdays)
    bgate_idx = [i for i in range(30, len(bdays)) if bgate[i] and bout[i]]

    print("\n| combo | train conf | train n | holdout conf | holdout n | "
          "med +30d train | missed train | adverse train | BH q | bitstamp conf | bitstamp n |")
    print("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for r in top:
        cols = [F[name] for name in r["combo"]]
        hs = score([i for i in hold_idx if all(col[i] for col in cols)], out)
        bcols = [bF[name] for name in r["combo"]]
        bs = score([i for i in bgate_idx if all(col[i] for col in bcols)], bout)
        r["hold"] = hs
        r["bitstamp"] = bs
        print(f"| {' + '.join(r['combo'])} | {r['conf']:.1%} | {r['n']} | "
              f"{hs['conf']:.1%} | {hs['n']} | {r['med30']:+.1%} | "
              f"{r['missed']:+.1%} | {r['adverse']:+.1%} | {r['q']:.3f} | "
              f"{bs['conf']:.1%} | {bs['n']} |"
              if hs and bs else f"| {' + '.join(r['combo'])} | incomplete |")

    good = [r for r in top if r["conf"] >= 0.65 and r.get("hold")
            and r["hold"]["n"] >= 10 and r["hold"]["conf"] >= 0.60
            and r.get("bitstamp")
            and abs(r["bitstamp"]["conf"] - r["conf"]) <= 0.10]
    print(f"\ngood (train>=65%, holdout>=60% n>=10, bitstamp within 10pp): "
          f"{len(good)}")
    for r in good:
        print(" GOOD:", " + ".join(r["combo"]))

    print("\nstability neighbours (train conf / n):")
    swaps = {"loc67": ["loc60", "loc75"], "rsi35": ["rsi30", "rsi40"],
             "rsi30": ["rsi35", "rsi40"]}
    for r in top[:10]:
        for name in r["combo"]:
            for alt in swaps.get(name, []):
                combo2 = tuple(alt if x == name else x for x in r["combo"])
                cols = [F[n2] for n2 in combo2]
                s = score([i for i in train_idx
                           if all(col[i] for col in cols)], out)
                print(f"  {' + '.join(r['combo'])} -> {name}=>{alt}: "
                      f"{s['conf']:.1%} n={s['n']}" if s else
                      f"  {' + '.join(r['combo'])} -> {name}=>{alt}: n=0")


if __name__ == "__main__":
    main()
