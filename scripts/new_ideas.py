#!/usr/bin/env python3
"""Round 28: new signal ideas not yet properly tested.

User Dec 7 2026: any new idea? Tested with quotable numbers,
knife-gate context, dedup 28d, uniform outcomes (conf28 = no new
low in 28d + higher close +30d; win30; median +30/+90; missed;
adverse; holdout 2023+). Bar: >=60% conf28, n>=20, holdout >=55%.

Ideas and keyless sources:
1. Coinbase volume spike + Coinbase share of Coinbase+Binance
   volume, daily and hourly (Coinbase Exchange candles, Binance
   spot klines). Hourly events scored at that day's daily close.
2. Open-interest reset: Gate.io contract_stats daily OI (only
   2023-10-11+, one venue) drop 1d/7d, OI in BTC terms drop,
   combined with funding capitulation cross within 7d.
   Binance OI history API is geo-blocked (451) and its public
   dumps are per-day zips; Bybit 403. Short history = thin n.
   (Dec 7 verification, see plan.md: Binance Vision daily metrics
   dumps back to 2020-09-01 give 1d OI drop <-10% 29.6% (8/27),
   best n>=20 cell 38.5% — family dead on a proper sample.)
3. Long liquidations flush: same Gate.io series (long_liq_usd),
   spike vs trailing 30d median. Same short-history caveat.
4. Options: Deribit DVOL daily spike/fade. Put-call skew: no ready
   keyless history series, but Deribit chart data serves expired
   instruments, so it is reconstructable in principle; last-trade
   closes are stale/noisy on volatile days and would need validation.
5. Stablecoin supply growth (DefiLlama total peggedUSD):
   7d/30d growth first crossing thresholds.
6. ETF flows: tested separately, see plan.md (TFTC keyless JSON
   from 2024-01-11; first inflow after >=5 outflow sessions 25.0%
   (2/8); 5-session cum >$500M 42.9% (6/14); streak 3 sessions
   53.3% (8/15), 5 sessions 63.6% (7/11), missed +11.8%; no true
   holdout). Not implemented in this script — its ETF section was
   never built; Farside is Cloudflare-blocked from this VM.
7. Exchange netflows + active addresses (CoinMetrics community
   FlowInExUSD/FlowOutExUSD/AdrActCnt, lagged 1d): net outflow
   spikes, active-address spikes.

Usage: python3 scripts/new_ideas.py
"""
import datetime
import os
import statistics as st
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import binance_daily, gate_flags, _get_json, _cached

UTC = datetime.timezone.utc


def daterange_chunks(start, end, days):
    cur = start
    while cur < end:
        nxt = min(end, cur + datetime.timedelta(days=days))
        yield cur, nxt
        cur = nxt


def coinbase_candles(granularity, start):
    """Coinbase BTC-USD candles: {ts: (open, close, volume)}."""
    def load():
        out = {}
        end = datetime.datetime.now(UTC).date() + datetime.timedelta(days=1)
        step = 300 if granularity == 86400 else 12  # <=300 candles/req
        for a, b in daterange_chunks(start, end, step):
            url = ("https://api.exchange.coinbase.com/products/BTC-USD/"
                   f"candles?granularity={granularity}"
                   f"&start={a.isoformat()}T00:00:00Z"
                   f"&end={b.isoformat()}T00:00:00Z")
            for r in _get_json(url):
                out[int(r[0])] = [float(r[3]), float(r[4]), float(r[5])]
        return out
    raw = _cached(f"coinbase_{granularity}.json", load)
    return {int(k): tuple(v) for k, v in raw.items()}


def binance_klines(interval, start_ms):
    """Binance spot klines: {ts_sec: (open, close, base_volume)}."""
    step_ms = 86400000 if interval == "1d" else 3600000

    def load():
        out, start = {}, start_ms
        while True:
            batch = _get_json(
                "https://data-api.binance.vision/api/v3/klines"
                f"?symbol=BTCUSDT&interval={interval}&limit=1000"
                f"&startTime={start}")
            if not batch:
                break
            for r in batch:
                out[int(r[0]) // 1000] = [float(r[1]), float(r[4]),
                                          float(r[5])]
            start = batch[-1][0] + step_ms
            if len(batch) < 1000:
                break
        return out
    raw = _cached(f"binance_{interval}_vol.json", load)
    return {int(k): tuple(v) for k, v in raw.items()}


def gate_stats():
    def load():
        return _get_json(
            "https://api.gateio.ws/api/v4/futures/usdt/contract_stats"
            "?contract=BTC_USDT&interval=1d&limit=2000")
    rows = _cached("gate_contract_stats.json", load)
    out = {}
    for r in rows:
        d = datetime.datetime.fromtimestamp(r["time"], UTC).date()
        out[d] = r
    return out


def dvol_daily():
    def load():
        out = {}
        start = int(datetime.datetime(2021, 1, 1, tzinfo=UTC).timestamp())
        end = int(datetime.datetime.now(UTC).timestamp())
        cur = start
        while cur < end:
            nxt = min(end, cur + 180 * 86400)
            d = _get_json(
                "https://www.deribit.com/api/v2/public/"
                "get_volatility_index_data?currency=BTC"
                f"&start_timestamp={cur * 1000}&end_timestamp={nxt * 1000}"
                "&resolution=86400")
            for r in d["result"]["data"]:
                out[int(r[0]) // 1000] = float(r[4])
            cur = nxt
        return out
    raw = _cached("deribit_dvol.json", load)
    return {datetime.datetime.fromtimestamp(int(k), UTC).date(): v
            for k, v in raw.items()}


def stablecoin_supply():
    def load():
        return _get_json("https://stablecoins.llama.fi/stablecoincharts/all")
    rows = _cached("defillama_stablecoins.json", load)
    out = {}
    for r in rows:
        d = datetime.datetime.fromtimestamp(int(r["date"]), UTC).date()
        v = r.get("totalCirculatingUSD", {}).get("peggedUSD")
        if v:
            out[d] = float(v)
    return out


def coinmetrics_flows():
    def load():
        url = ("https://community-api.coinmetrics.io/v4/timeseries/"
               "asset-metrics?assets=btc&metrics=AdrActCnt,FlowInExUSD,"
               "FlowOutExUSD&frequency=1d&start_time=2017-08-01"
               "&page_size=10000")
        return _get_json(url)["data"]
    rows = _cached("coinmetrics_flows.json", load)
    out = {}
    for r in rows:
        d = datetime.date.fromisoformat(r["time"][:10])
        try:
            out[d] = (float(r["AdrActCnt"]), float(r["FlowInExUSD"]),
                      float(r["FlowOutExUSD"]))
        except (KeyError, TypeError, ValueError):
            continue
    return out


def main():
    days = binance_daily()
    dates = [d[0] for d in days]
    didx = {d: i for i, d in enumerate(dates)}
    closes = [d[3] for d in days]
    lows = [d[2] for d in days]
    gate = gate_flags(days)

    def dedup(idxs):
        out, last = [], None
        for i in sorted(set(idxs)):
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
            rows.append(dict(
                conf=(min(lows[i + 1:i + 29]) >= ep_low
                      and closes[i + 30] > closes[i]),
                win30=closes[i + 30] > closes[i],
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
        hold = [r for r in rows if r["hold"]]
        h = (f"{100*st.mean([r['conf'] for r in hold]):.1f}% "
             f"({sum(r['conf'] for r in hold)}/{len(hold)})"
             if hold else "n=0")
        r90 = [r["r90"] for r in rows if r["r90"] is not None]
        return (f"conf28 {100*conf/n:.1f}% ({conf}/{n}) | "
                f"win30 {100*st.mean([r['win30'] for r in rows]):.1f}% | "
                f"med+30 {100*st.median([r['r30'] for r in rows]):+.1f}% | "
                f"med+90 {100*st.median(r90):+.1f}% (n={len(r90)}) | "
                f"missed {100*st.median([r['missed'] for r in rows]):+.1f}% | "
                f"adverse {100*st.median([r['adverse'] for r in rows]):+.1f}% | "
                f"holdout {h}")

    results = []

    def add(name, idxs):
        rows = score([i for i in idxs if gate[i]])
        results.append((name, rows))
        print(f"{name}: {fmt(rows)}")

    def first_cross(cond):
        out, prev = [], False
        for i, c in enumerate(cond):
            if c and not prev:
                out.append(i)
            prev = bool(c)
        return out

    print(f"Binance daily {dates[0]}..{dates[-1]}")

    # ---- 1. Coinbase volume / share, daily ----
    print("\n== 1. Coinbase volume and share (daily) ==")
    cb_d = coinbase_candles(86400, datetime.date(2017, 8, 1))
    bn_d = binance_klines("1d", 1501545600000)
    cb_vol, share, cb_up = {}, {}, {}
    for ts, (o, c, v) in cb_d.items():
        d = datetime.datetime.fromtimestamp(ts, UTC).date()
        cb_vol[d], cb_up[d] = v, c > o
        if ts in bn_d and v + bn_d[ts][2] > 0:
            share[d] = v / (v + bn_d[ts][2])
    print(f"coinbase daily {min(cb_vol)}..{max(cb_vol)}, "
          f"share days {len(share)}")

    def aligned(table):
        return [table.get(d) for d in dates]

    cv, sh = aligned(cb_vol), aligned(share)
    for mult in (2.0, 3.0):
        cond = [False] * len(days)
        for i in range(30, len(days)):
            prev = [x for x in cv[i - 30:i] if x]
            if cv[i] and len(prev) >= 20:
                cond[i] = (cv[i] > mult * st.mean(prev)
                           and cb_up.get(dates[i], False))
        add(f"coinbase daily volume >{mult:g}x 30d mean, up day",
            first_cross(cond))
    for mult in (1.5, 2.0):
        cond = [False] * len(days)
        for i in range(30, len(days)):
            prev = [x for x in sh[i - 30:i] if x]
            if sh[i] and len(prev) >= 20:
                cond[i] = sh[i] > mult * st.mean(prev)
        add(f"coinbase share >{mult:g}x 30d mean share",
            first_cross(cond))
    cond = [False] * len(days)
    for i in range(37, len(days)):
        w7 = [x for x in sh[i - 6:i + 1] if x]
        prev = [x for x in sh[i - 36:i - 6] if x]
        if len(w7) >= 5 and len(prev) >= 20:
            cond[i] = st.mean(w7) > 1.5 * st.mean(prev)
    add("coinbase share 7d mean >1.5x prior 30d (share rising)",
        first_cross(cond))

    # ---- 1b. Coinbase volume / share, hourly (from 2020) ----
    print("\n== 1b. Coinbase volume and share (hourly, scored at day close) ==")
    cb_h = coinbase_candles(3600, datetime.date(2020, 1, 1))
    bn_h = binance_klines("1h", 1577836800000)
    hours = sorted(set(cb_h) & set(bn_h))
    print(f"hourly overlap {len(hours)} hours from "
          f"{datetime.datetime.fromtimestamp(hours[0], UTC)}")
    h_share = [cb_h[t][2] / (cb_h[t][2] + bn_h[t][2])
               if cb_h[t][2] + bn_h[t][2] > 0 else 0 for t in hours]
    h_vol = [cb_h[t][2] for t in hours]

    def hourly_events(vals, mult, need_up):
        out, prev = [], False
        pref = [0.0]
        for x in vals:
            pref.append(pref[-1] + x)
        for i in range(24, len(hours)):
            if hours[i] - hours[i - 24] != 24 * 3600:
                prev = False
                continue
            mean24 = (pref[i] - pref[i - 24]) / 24
            cond = vals[i] > mult * mean24
            if need_up:
                cond = cond and cb_h[hours[i]][1] > cb_h[hours[i]][0]
            if cond and not prev:
                d = datetime.datetime.fromtimestamp(hours[i], UTC).date()
                if d in didx:
                    out.append(didx[d])
            prev = cond
        return out

    add("coinbase hourly volume >2x prev24h mean, up hour",
        hourly_events(h_vol, 2.0, True))
    add("coinbase hourly share >2x prev24h mean share",
        hourly_events(h_share, 2.0, False))
    add("coinbase hourly share >1.5x prev24h mean share",
        hourly_events(h_share, 1.5, False))

    # ---- 2+3. Gate OI reset + long liquidations (2023-10+) ----
    print("\n== 2/3. Open interest reset + long liquidations (Gate, 2023-10+) ==")
    gs = gate_stats()
    print(f"gate stats {min(gs)}..{max(gs)} ({len(gs)} days)")
    oi = aligned({d: float(r["open_interest_usd"]) for d, r in gs.items()})
    liq = aligned({d: float(r.get("long_liq_usd_new")
                             or r.get("long_liq_usd") or 0)
                   for d, r in gs.items()})
    oi_btc = [oi[i] / closes[i] if oi[i] else None for i in range(len(days))]
    for lag, thr in ((1, -0.10), (1, -0.15), (1, -0.20),
                     (7, -0.20), (7, -0.30)):
        cond = [bool(oi[i] and oi[i - lag]
                     and oi[i] / oi[i - lag] - 1 < thr)
                if i >= lag else False for i in range(len(days))]
        add(f"OI USD drop {lag}d < {thr:.0%}", first_cross(cond))
    cond = [bool(oi_btc[i] and oi_btc[i - 7]
                 and oi_btc[i] / oi_btc[i - 7] - 1 < -0.20)
            if i >= 7 else False for i in range(len(days))]
    add("OI in BTC terms drop 7d < -20%", first_cross(cond))
    for mult in (3.0, 5.0):
        cond = [False] * len(days)
        for i in range(30, len(days)):
            prev = [x for x in liq[i - 30:i] if x is not None]
            if liq[i] is not None and len(prev) >= 20:
                cond[i] = liq[i] > mult * max(st.median(prev), 1.0)
        add(f"long liquidations >{mult:g}x 30d median (Gate)",
            first_cross(cond))
    # OI drop + funding cross within 7d
    try:
        from funding import load_funding, find_fires
        from common import CACHE
        crosses = find_fires(load_funding(Path(CACHE)))["capitulation cross"]
        cross_days = sorted({didx[datetime.datetime.fromtimestamp(ts, UTC).date()]
                             for ts in crosses
                             if datetime.datetime.fromtimestamp(ts, UTC).date()
                             in didx})
        oi_drop = [i for i in range(7, len(days))
                   if oi[i] and oi[i - 7] and oi[i] / oi[i - 7] - 1 < -0.20]
        sel = [i for i in cross_days
               if any(0 <= i - j <= 7 for j in oi_drop)]
        print(f"funding cross alone (daily entry): "
              f"{fmt(score([i for i in cross_days if gate[i]]))}")
        add("funding cross within 7d after OI 7d drop <-20%", sel)
    except Exception as e:
        print(f"funding combo unavailable: {e}")

    # ---- 4. Deribit DVOL ----
    print("\n== 4. Deribit DVOL spike/fade ==")
    dv_map = dvol_daily()
    print(f"dvol {min(dv_map)}..{max(dv_map)}")
    dv = aligned(dv_map)
    for thr in (80, 100):
        cond = [bool(dv[i] and dv[i] > thr
                     and (dv[i - 1] is None or dv[i - 1] <= thr))
                if i else False for i in range(len(days))]
        add(f"DVOL first cross above {thr}", [i for i, c in enumerate(cond) if c])
    cond = [False] * len(days)
    for i in range(28, len(days)):
        window = [x for x in dv[i - 28:i] if x]
        if dv[i] and window and max(window) > 80:
            cond[i] = dv[i] < 0.7 * max(window)
    add("DVOL fade: >80 in prior 28d, now <70% of that max",
        first_cross(cond))
    cond = [False] * len(days)
    for i in range(7, len(days)):
        if dv[i] and dv[i - 7]:
            cond[i] = dv[i] / dv[i - 7] - 1 > 0.5
    add("DVOL spike +50% in 7d", first_cross(cond))

    # ---- 5. Stablecoin supply growth ----
    print("\n== 5. Stablecoin supply growth (DefiLlama) ==")
    sc_map = stablecoin_supply()
    print(f"stablecoin supply {min(sc_map)}..{max(sc_map)}")
    sc = aligned(sc_map)
    for lag, thr in ((7, 0.01), (7, 0.02), (30, 0.02), (30, 0.05)):
        cond = [bool(sc[i] and sc[i - lag]
                     and sc[i] / sc[i - lag] - 1 > thr)
                if i >= lag else False for i in range(len(days))]
        add(f"stablecoin supply growth {lag}d > {thr:.0%}",
            first_cross(cond))

    # ---- 7. Exchange netflows + active addresses (lag 1d) ----
    print("\n== 7. Exchange netflows + active addresses (CoinMetrics, lag1) ==")
    cm = coinmetrics_flows()
    print(f"coinmetrics flows {min(cm)}..{max(cm)}")
    net = [None] * len(days)   # outflow - inflow, lagged 1d
    act = [None] * len(days)
    for i, d in enumerate(dates):
        prev = cm.get(d - datetime.timedelta(days=1))
        if prev:
            act[i] = prev[0]
            net[i] = prev[2] - prev[1]
    for mult in (2.0, 3.0):
        cond = [False] * len(days)
        for i in range(30, len(days)):
            prev = [x for x in net[i - 30:i] if x is not None]
            if net[i] is not None and len(prev) >= 20:
                cond[i] = net[i] > mult * max(st.median(
                    [abs(x) for x in prev]), 1.0) and net[i] > 0
        add(f"net exchange outflow >{mult:g}x 30d median |net|",
            first_cross(cond))
    cond = [False] * len(days)
    for i in range(7, len(days)):
        w = [x for x in net[i - 6:i + 1] if x is not None]
        if len(w) >= 5:
            cond[i] = sum(w) > 0
    add("7d cumulative net outflow > 0 (first day)", first_cross(cond))
    for mult in (1.5, 2.0):
        cond = [False] * len(days)
        for i in range(30, len(days)):
            prev = [x for x in act[i - 30:i] if x]
            if act[i] and len(prev) >= 20:
                cond[i] = act[i] > mult * st.mean(prev)
        add(f"active addresses >{mult:g}x 30d mean", first_cross(cond))

    print("\n== Data gaps / corrections (Dec 7, see plan.md) ==")
    print("ETF flows: tested separately on TFTC (2024-01-11+); best "
          "cell streak 5 sessions 63.6% (7/11), missed +11.8%.")
    print("Put-call skew: no ready keyless series; Deribit chart data "
          "serves expired instruments, reconstructable in principle, "
          "needs validation (last-trade closes stale/noisy).")
    print("OI/liquidations in this script: Gate only, 2023-10-11+; "
          "Binance Vision dumps from 2020-09-01 give 1d OI <-10% "
          "29.6% (8/27), best n>=20 cell 38.5%.")

    print("\n== Ranked by conf28 (n>=10) ==")
    ranked = sorted(
        ((st.mean([r["conf"] for r in rows]), len(rows), name)
         for name, rows in results if len(rows) >= 10), reverse=True)
    for conf, n, name in ranked:
        print(f"{100*conf:.1f}% n={n} {name}")


if __name__ == "__main__":
    main()
