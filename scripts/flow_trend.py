#!/usr/bin/env python3
"""
BTC money-flow signals as TREND-CHANGE indicators — event study (round 29).

Question (Den, Dec 9 2026): do BTC inflows/outflows call a change of trend,
tested the same way as the volume / Coinbase-premium / funding signals in
dzianisv/btc-dip-backtests (first-crossing events, dedup, base-rate control,
holdout split, n always printed)?

Signals (all real, keyless data, cached in ~/.cache/btc-flow-trend/):
  A. US spot BTC ETF net flows, daily — Farside all-data table (primary),
     cross-checked against the TFTC tracker (CC BY 4.0). 2024-01-11 onward.
  B. Exchange netflows (FlowInExNtv - FlowOutExNtv, BTC) and exchange balance
     (SplyExNtv) — CoinMetrics community API. 2017 onward in this test.
  C. Stablecoin supply (USDT + USDC circulating, DefiLlama) as a liquidity
     inflow proxy. 2018 onward.
  Price: Binance BTCUSDT spot daily klines (data-api.binance.vision).

Trend changes (targets), on Sat-Fri weekly closes (Friday UTC daily close):
  MA30  = 30-week simple MA of weekly closes; slope = MA30 vs 4 weeks earlier.
  Stage 2 week: close > MA30 and MA30 rising.  Stage 4: close < MA30 and falling.
  BULL TURN = first Stage-2 week with no Stage-2 week in the prior 8 weeks.
  BEAR TURN = first Stage-4 week with no Stage-4 week in the prior 8 weeks.
  Secondary: weekly close crossing MA30 (up / down), same 8-week dedup.

Look-ahead control: every flow series is lagged 1 calendar day before it is
sampled at the Friday close (ETF flows for a session publish after the US
close; CoinMetrics/DefiLlama daily values settle after the UTC day).

Metrics per signal (events = first week the rule turns true, then any event
within 4 weeks of a kept one dropped):
  - fwd 1w / 4w / 12w: mean + median return, and "right-way" rate (bull: >0,
    bear: <0) vs the unconditional base rate over the same window.
  - permutation p-value: mean 4w / 12w fwd return vs 5,000 random draws of the
    same number of weeks from the same window (one-sided, signal direction).
  - turn precision: share of events followed by a same-direction turn within
    the next 8 weeks, vs the base rate of a random week (lift).
  - recall: share of same-direction turns that had an event in the prior 8 weeks.
  - lead: median weeks from event to the turn (hits only); "late" share =
    events that came after a same-direction turn in the prior 8 weeks.
  - holdout: exchange/stablecoin in-sample <2023-01-01, out-of-sample >=2023
    (same split as btc-dip-backtests); ETF: 2024-01..2025-06 vs 2025-07..now.
State tests (every week, not events): fwd 4w/12w when the 4-week flow is
positive vs negative.

Educational analysis only — not financial advice.
Run from repo root:  python3 scripts/flow_trend.py
Needs numpy and pandas. Cached under ~/.cache/btc-flow-trend/ (not the
shared ~/.cache/btc-dip-backtests/ tree: that binance_daily.json has a
different shape).
"""
import datetime as dt
import html
import json
import os
import random
import re
import time
import urllib.request

import numpy as np
import pandas as pd

UA = {"User-Agent": "Mozilla/5.0 (btc-flow-trend backtest)"}
CACHE = os.path.expanduser("~/.cache/btc-flow-trend")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W_TURN = 8          # weeks: turn window for precision / recall
DEDUP = 4           # weeks: event dedup
SPLIT = pd.Timestamp("2023-01-01")
ETF_SPLIT = pd.Timestamp("2025-07-01")
N_PERM = 5000
random.seed(29)
np.random.seed(29)


# ------------------------------------------------------------------ data
def _get(url, raw=False):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=90) as r:
        b = r.read()
    return b.decode("utf-8", "replace") if raw else json.loads(b)


def _cached(name, loader, ttl_h=12):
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
    s = pd.Series({pd.Timestamp(r[0], unit="ms"): float(r[1]) for r in rows})
    today = pd.Timestamp(dt.datetime.now(dt.timezone.utc).date())
    return s[s.index < today]          # drop the incomplete UTC day


def _num(c):
    c = html.unescape(re.sub(r"<.*?>", "", c)).replace("\xa0", "").strip()
    c = c.replace(",", "")
    if c in ("", "-"):
        return None
    neg = c.startswith("(") and c.endswith(")")
    try:
        v = float(c.strip("()"))
    except ValueError:
        return None
    return -v if neg else v


def farside_etf():
    """Daily total net flow, US$m -> US$. Farside all-data table."""
    def load():
        s = _get("https://farside.co.uk/bitcoin-etf-flow-all-data/", raw=True)
        out = {}
        for r in re.findall(r"<tr.*?</tr>", s, re.S):
            cells = re.findall(r"<t[dh].*?</t[dh]>", r, re.S)
            if len(cells) < 3:
                continue
            d0 = html.unescape(re.sub(r"<.*?>", "", cells[0])).strip()
            try:
                d = dt.datetime.strptime(d0, "%d %b %Y").date().isoformat()
            except ValueError:
                continue
            tot = _num(cells[-1])
            if tot is not None:
                out[d] = tot * 1e6
        return out
    d = _cached("farside_btc_etf.json", load)
    return pd.Series({pd.Timestamp(k): v for k, v in d.items()}).sort_index()


def tftc_etf():
    def load():
        d = _get("https://www.tftc.io/bitcoin-etf-flows/data.json")
        return {x["date"]: x["netFlowUsd"] for x in d["days"]
                if x.get("netFlowUsd") is not None}
    d = _cached("tftc_btc_etf.json", load)
    return pd.Series({pd.Timestamp(k): float(v) for k, v in d.items()}).sort_index()


def coinmetrics():
    def load():
        url = ("https://community-api.coinmetrics.io/v4/timeseries/asset-metrics"
               "?assets=btc&metrics=FlowInExNtv,FlowOutExNtv,SplyExNtv"
               "&frequency=1d&start_time=2016-01-01&page_size=10000"
               "&paging_from=start")
        rows = []
        while url:
            j = _get(url)
            rows += [[r["time"][:10], r.get("FlowInExNtv"), r.get("FlowOutExNtv"),
                      r.get("SplyExNtv")] for r in j["data"]]
            url = j.get("next_page_url")
        return rows
    rows = _cached("coinmetrics_exchange.json", load)
    df = pd.DataFrame(rows, columns=["d", "fin", "fout", "bal"])
    df["d"] = pd.to_datetime(df["d"])
    df = df.set_index("d").apply(pd.to_numeric, errors="coerce").dropna()
    df["net"] = df["fin"] - df["fout"]      # + = coins INTO exchanges
    return df


def stablecoins():
    def load():
        out = {}
        for sid in (1, 2):                  # 1 = USDT, 2 = USDC
            for r in _get(f"https://stablecoins.llama.fi/stablecoincharts/all?stablecoin={sid}"):
                v = r.get("totalCirculatingUSD", {}).get("peggedUSD")
                if v:
                    out.setdefault(r["date"], {})[str(sid)] = float(v)
        return out
    d = _cached("defillama_usdt_usdc.json", load)
    s = pd.Series({pd.Timestamp(int(k), unit="s").normalize(): v.get("1", 0) + v.get("2", 0)
                   for k, v in d.items() if "1" in v})
    return s.sort_index()


# ------------------------------------------------------------- weekly frame
def weekly_price(px):
    wk = px.resample("W-FRI").last().dropna()
    if wk.index[-1] > px.index[-1]:          # incomplete final week
        wk = wk.iloc[:-1]
    df = pd.DataFrame({"close": wk})
    df["ma30"] = df.close.rolling(30).mean()
    df["slope"] = df.ma30 - df.ma30.shift(4)
    st = np.where((df.close > df.ma30) & (df.slope > 0), 2,
                  np.where((df.close < df.ma30) & (df.slope < 0), 4, 0))
    df["stage"] = np.where(df.ma30.isna() | df.slope.isna(), np.nan, st)
    for h in (1, 4, 12):
        df[f"f{h}"] = df.close.shift(-h) / df.close - 1
    s2 = (df.stage == 2).astype(int)
    s4 = (df.stage == 4).astype(int)
    prev2 = s2.shift(1).rolling(W_TURN, min_periods=1).max()
    prev4 = s4.shift(1).rolling(W_TURN, min_periods=1).max()
    df["bull_turn"] = (s2 == 1) & (prev2 == 0)
    df["bear_turn"] = (s4 == 1) & (prev4 == 0)
    above = (df.close > df.ma30).astype(int)
    up = (above == 1) & (above.shift(1) == 0) & df.ma30.notna() & df.ma30.shift(1).notna()
    dn = (above == 0) & (above.shift(1) == 1) & df.ma30.notna() & df.ma30.shift(1).notna()
    df["ma_up"] = _dedup_bool(up, W_TURN)
    df["ma_dn"] = _dedup_bool(dn, W_TURN)
    return df


def _dedup_bool(b, gap):
    out, last = [], -10**9
    for i, v in enumerate(b.values):
        keep = bool(v) and i - last > gap
        if keep:
            last = i
        out.append(keep)
    return pd.Series(out, index=b.index)


def sample_lagged(daily, weeks_idx):
    """Value known at each Friday close using data dated <= Thursday (1-day lag)."""
    lagged = daily.copy()
    lagged.index = lagged.index + pd.Timedelta(days=1)
    return lagged.reindex(lagged.index.union(weeks_idx)).ffill().reindex(weeks_idx)


def first_cross(cond):
    c = cond.fillna(False).astype(bool)
    return c & ~c.shift(1, fill_value=False)


def zexp(x, minp=26):
    """Expanding z-score using only past values (no look-ahead)."""
    m = x.shift(1).expanding(minp).mean()
    s = x.shift(1).expanding(minp).std()
    return (x - m) / s


def zroll(x, win=52, minp=26):
    m = x.shift(1).rolling(win, minp).mean()
    s = x.shift(1).rolling(win, minp).std()
    return (x - m) / s


def streak(sign):
    out, run = [], 0
    for v in sign.values:
        if np.isnan(v):
            run = 0
        elif run == 0 or np.sign(run) != v:
            run = int(v)
        else:
            run += int(v)
        out.append(run)
    return pd.Series(out, index=sign.index)


# ------------------------------------------------------------------ scoring
VARIANTS = []


def score(name, family, direction, ev, W, lo, hi, split, note=""):
    VARIANTS.append(name)
    win = (W.index >= lo) & (W.index <= hi)
    Wn = W[win]
    ev = _dedup_bool(ev[win].fillna(False), DEDUP)
    idx = np.where(ev.values)[0]
    sgn = 1 if direction == "bull" else -1
    turn = Wn["bull_turn"] if direction == "bull" else Wn["bear_turn"]
    turn_i = np.where(turn.values)[0]
    row = dict(name=name, family=family, dir=direction, n=len(idx), note=note)
    for h in (1, 4, 12):
        f = Wn[f"f{h}"].values
        fe = f[idx]
        fe = fe[~np.isnan(fe)]
        base = f[~np.isnan(f)]
        row[f"n{h}"] = len(fe)
        row[f"mean{h}"] = fe.mean() if len(fe) else np.nan
        row[f"med{h}"] = np.median(fe) if len(fe) else np.nan
        row[f"right{h}"] = (np.sign(fe) == sgn).mean() if len(fe) else np.nan
        row[f"base_right{h}"] = (np.sign(base) == sgn).mean()
        row[f"base_mean{h}"] = base.mean()
        if h in (4, 12) and len(fe) >= 3:
            draws = np.array([np.random.choice(base, len(fe), replace=False).mean()
                              for _ in range(N_PERM)])
            row[f"p{h}"] = ((draws >= fe.mean()).mean() if sgn > 0
                            else (draws <= fe.mean()).mean())
        else:
            row[f"p{h}"] = np.nan
    # turn precision / recall / lead
    n_w = len(Wn)
    has_next = np.array([any((t > i) and (t <= i + W_TURN) for t in turn_i) or
                         (i in turn_i) for i in range(n_w)])
    valid = np.arange(n_w) <= n_w - 1 - W_TURN
    base_prec = has_next[valid].mean() if valid.any() else np.nan
    ev_valid = [i for i in idx if valid[i]]
    hits, leads, late = 0, [], 0
    for i in ev_valid:
        nxt = [t - i for t in turn_i if 0 <= t - i <= W_TURN]
        if nxt:
            hits += 1
            leads.append(min(nxt))
    for i in idx:
        if any(0 < i - t <= W_TURN for t in turn_i):
            late += 1
    rec = [t for t in turn_i if any(0 <= t - i <= W_TURN for i in idx)]
    row.update(prec=hits / len(ev_valid) if ev_valid else np.nan, n_prec=len(ev_valid),
               base_prec=base_prec, lead=np.median(leads) if leads else np.nan,
               late=late / len(idx) if len(idx) else np.nan,
               recall=len(rec) / len(turn_i) if len(turn_i) else np.nan, n_turns=len(turn_i))
    # holdout
    for tag, m in (("is", Wn.index < split), ("oos", Wn.index >= split)):
        ii = [i for i in idx if m[i]]
        f4 = Wn["f4"].values[ii]
        f4 = f4[~np.isnan(f4)]
        b4 = Wn["f4"].values[m]
        b4 = b4[~np.isnan(b4)]
        row[f"{tag}_n"] = len(f4)
        row[f"{tag}_right4"] = (np.sign(f4) == sgn).mean() if len(f4) else np.nan
        row[f"{tag}_base4"] = (np.sign(b4) == sgn).mean() if len(b4) else np.nan
        row[f"{tag}_mean4"] = f4.mean() if len(f4) else np.nan
    row["dates"] = [d.strftime("%Y-%m-%d") for d in Wn.index[idx]]
    return row


def state_test(name, state, W, lo, hi):
    VARIANTS.append(name)
    m = (W.index >= lo) & (W.index <= hi)
    out = []
    for lab, cond in (("flow>0", state > 0), ("flow<0", state < 0)):
        c = cond & m
        r = dict(name=name, state=lab, weeks=int(c.sum()))
        for h in (4, 12):
            f = W.loc[c, f"f{h}"].dropna()
            r[f"mean{h}"], r[f"up{h}"], r[f"n{h}"] = f.mean(), (f > 0).mean(), len(f)
        out.append(r)
    return out


def pct(x, d=1):
    return "  n/a" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x*100:+.{d}f}%"


def rate(x):
    return " n/a" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x*100:.0f}%"


# --------------------------------------------------------------------- main
def main():
    print("Loading data ...")
    px = binance_daily()
    W = weekly_price(px)
    far = farside_etf()
    tf = tftc_etf()
    cm = coinmetrics()
    sc = stablecoins()
    print(f"  Binance BTCUSDT daily {px.index[0].date()} .. {px.index[-1].date()} ({len(px)})")
    print(f"  Weekly bars {W.index[0].date()} .. {W.index[-1].date()} ({len(W)}); "
          f"stage labels from {W.stage.first_valid_index().date()}")
    print(f"  Farside ETF daily {far.index[0].date()} .. {far.index[-1].date()} ({len(far)} sessions)")
    print(f"  TFTC ETF daily    {tf.index[0].date()} .. {tf.index[-1].date()} ({len(tf)} sessions)")
    j = pd.concat([far.rename("far"), tf.rename("tftc")], axis=1).dropna()
    diff = (j.far - j.tftc).abs()
    print(f"  Farside vs TFTC overlap {len(j)} sessions; |diff| median ${diff.median()/1e6:.1f}M, "
          f"max ${diff.max()/1e6:.1f}M; days >$25M apart: {(diff > 25e6).sum()}")
    print(f"  CoinMetrics exchange flows {cm.index[0].date()} .. {cm.index[-1].date()} ({len(cm)})")
    print(f"  DefiLlama USDT+USDC {sc.index[0].date()} .. {sc.index[-1].date()} ({len(sc)})")

    # Farside primary; fill any Farside gaps with TFTC
    etf = far.combine_first(tf).sort_index()
    etf_d = etf.asfreq("D").fillna(0.0)          # weekends = no session = 0
    idx = W.index

    # --- turn calendar
    print(f"\nTrend turns (weekly, Stage per Weinstein, 8-wk dedup):")
    bt = W.index[W.bull_turn]
    br = W.index[W.bear_turn]
    print(f"  BULL (Stage-2 entries) n={len(bt)}: " + ", ".join(d.strftime('%Y-%m-%d') for d in bt))
    print(f"  BEAR (Stage-4 entries) n={len(br)}: " + ", ".join(d.strftime('%Y-%m-%d') for d in br))

    rows, states = [], []
    end = W.index[-1]

    # ---------------- A. ETF flows (window: first full week after launch)
    elo = pd.Timestamp("2024-01-19")
    e_wk = sample_lagged(etf_d.rolling(7).sum(), idx)      # Fri..Thu week sum
    e5 = sample_lagged(etf_d.rolling(7).sum(), idx)         # 5 sessions ~ 7 cal days
    e20 = sample_lagged(etf_d.rolling(28).sum(), idx)       # ~20 sessions
    e_wk = e_wk.where(idx >= elo)
    e20 = e20.where(idx >= pd.Timestamp("2024-02-09"))
    ez = zexp(e_wk, minp=12)
    est = streak(np.sign(e_wk))
    A = []
    A.append(score("ETF weekly sum z > +1.5", "ETF", "bull", first_cross(ez > 1.5), W, elo, end, ETF_SPLIT))
    A.append(score("ETF weekly sum z < -1.5", "ETF", "bear", first_cross(ez < -1.5), W, elo, end, ETF_SPLIT))
    A.append(score("ETF weekly z < -1.5 (contrarian buy)", "ETF", "bull", first_cross(ez < -1.5), W, elo, end, ETF_SPLIT))
    A.append(score("ETF 20-session sum flips - to +", "ETF", "bull", first_cross(e20 > 0) & (e20.shift(1) <= 0), W, elo, end, ETF_SPLIT))
    A.append(score("ETF 20-session sum flips + to -", "ETF", "bear", first_cross(e20 < 0) & (e20.shift(1) >= 0), W, elo, end, ETF_SPLIT))
    A.append(score("ETF first inflow week after >=3 outflow weeks", "ETF", "bull", (est == 1) & (est.shift(1) <= -3), W, elo, end, ETF_SPLIT))
    A.append(score("ETF first outflow week after >=3 inflow weeks", "ETF", "bear", (est == -1) & (est.shift(1) >= 3), W, elo, end, ETF_SPLIT))
    A.append(score("ETF outflow streak reaches 4 weeks", "ETF", "bear", est == -4, W, elo, end, ETF_SPLIT))
    A.append(score("ETF outflow streak reaches 4 weeks (contrarian buy)", "ETF", "bull", est == -4, W, elo, end, ETF_SPLIT))
    A.append(score("ETF outflow streak reaches 6 weeks (contrarian buy)", "ETF", "bull", est == -6, W, elo, end, ETF_SPLIT))
    A.append(score("ETF inflow streak reaches 4 weeks", "ETF", "bull", est == 4, W, elo, end, ETF_SPLIT))
    rows += A
    states += state_test("ETF 20-session sum sign", e20, W, elo, end)

    # ---------------- B. Exchange flows (CoinMetrics), BTC units
    xlo = pd.Timestamp("2017-03-01")
    xnet_wk = sample_lagged(cm.net.rolling(7).sum(), idx)
    xnet4 = sample_lagged(cm.net.rolling(28).sum(), idx)
    xbal = sample_lagged(cm.bal, idx)
    xbal4 = xbal / xbal.shift(4) - 1
    xbal13 = xbal / xbal.shift(13) - 1
    xz = zroll(xnet_wk)
    xb13z = zroll(xbal13)
    xst = streak(np.sign(xnet_wk))
    B = []
    B.append(score("Exch weekly netflow z < -1.5 (big outflow)", "Exchange", "bull", first_cross(xz < -1.5), W, xlo, end, SPLIT))
    B.append(score("Exch weekly netflow z > +1.5 (big inflow)", "Exchange", "bear", first_cross(xz > 1.5), W, xlo, end, SPLIT))
    B.append(score("Exch balance 4w change flips to falling", "Exchange", "bull", first_cross(xbal4 < 0), W, xlo, end, SPLIT))
    B.append(score("Exch balance 4w change flips to rising", "Exchange", "bear", first_cross(xbal4 > 0), W, xlo, end, SPLIT))
    B.append(score("Exch balance 13w change z < -1.5", "Exchange", "bull", first_cross(xb13z < -1.5), W, xlo, end, SPLIT))
    B.append(score("Exch balance 13w change z > +1.5", "Exchange", "bear", first_cross(xb13z > 1.5), W, xlo, end, SPLIT))
    B.append(score("Exch net outflow streak reaches 4 weeks", "Exchange", "bull", xst == -4, W, xlo, end, SPLIT))
    B.append(score("Exch net inflow streak reaches 4 weeks", "Exchange", "bear", xst == 4, W, xlo, end, SPLIT))
    rows += B
    states += state_test("Exch 4w netflow sign (+ = into exchanges)", xnet4, W, xlo, end)

    # ---------------- C. Stablecoins
    slo = pd.Timestamp("2018-06-01")
    ssc = sample_lagged(sc, idx)
    g4 = ssc / ssc.shift(4) - 1
    g13 = ssc / ssc.shift(13) - 1
    g4z = zroll(g4)
    C = []
    C.append(score("USDT+USDC 4w growth flips + (from <=0)", "Stablecoin", "bull", first_cross(g4 > 0), W, slo, end, SPLIT))
    C.append(score("USDT+USDC 4w growth flips - (from >=0)", "Stablecoin", "bear", first_cross(g4 < 0), W, slo, end, SPLIT))
    C.append(score("USDT+USDC 4w growth z > +1.5", "Stablecoin", "bull", first_cross(g4z > 1.5), W, slo, end, SPLIT))
    C.append(score("USDT+USDC 4w growth z < -1.5", "Stablecoin", "bear", first_cross(g4z < -1.5), W, slo, end, SPLIT))
    C.append(score("USDT+USDC 13w growth flips +", "Stablecoin", "bull", first_cross(g13 > 0), W, slo, end, SPLIT))
    C.append(score("USDT+USDC 13w growth flips -", "Stablecoin", "bear", first_cross(g13 < 0), W, slo, end, SPLIT))
    rows += C
    states += state_test("USDT+USDC 4w growth sign", g4, W, slo, end)

    # ---------------- print
    print(f"\n=== EVENT STUDY  (variants tried: {len(VARIANTS)} incl. state tests) ===")
    print("right4 = share of events where the 4w move went the signal's way; base = same for every week in window.")
    print("prec = turn within 8w after event (base = random week).  p4/p12 = permutation p, mean fwd return.\n")
    hdr = (f"{'signal':52s} {'dir':4s} {'n':>3s} | {'1w':>7s} {'4w':>7s} {'12w':>7s} | "
           f"{'right4':>6s} {'base':>5s} {'right12':>7s} {'base':>5s} | {'p4':>5s} {'p12':>5s} | "
           f"{'prec':>5s} {'base':>5s} {'rec':>4s} {'lead':>4s} {'late':>4s} | {'IS r4 (n)':>11s} {'OOS r4 (n)':>11s}")
    for fam in ("ETF", "Exchange", "Stablecoin"):
        print(f"-- {fam} --")
        print(hdr)
        for r in [x for x in rows if x["family"] == fam]:
            print(f"{r['name'][:52]:52s} {r['dir']:4s} {r['n']:>3d} | {pct(r['mean1']):>7s} {pct(r['mean4']):>7s} {pct(r['mean12']):>7s} | "
                  f"{rate(r['right4']):>6s} {rate(r['base_right4']):>5s} {rate(r['right12']):>7s} {rate(r['base_right12']):>5s} | "
                  f"{r['p4']:5.2f} {r['p12']:5.2f} | "
                  f"{rate(r['prec']):>5s} {rate(r['base_prec']):>5s} {rate(r['recall']):>4s} "
                  f"{(str(int(r['lead'])) if not np.isnan(r['lead']) else '-'):>4s} {rate(r['late']):>4s} | "
                  f"{rate(r['is_right4']):>4s} ({r['is_n']:>2d})  {rate(r['oos_right4']):>4s} ({r['oos_n']:>2d})")
        print()
    print("Base mean fwd return per window (all weeks):")
    for fam, lo in (("ETF", elo), ("Exchange", xlo), ("Stablecoin", slo)):
        m = W.index >= lo
        print(f"  {fam:10s} from {lo.date()}: 1w {pct(W.f1[m].mean())}  4w {pct(W.f4[m].mean())}  12w {pct(W.f12[m].mean())}"
              f"  P(up4w) {rate((W.f4[m].dropna() > 0).mean())}  turns bull {int(W.bull_turn[m].sum())} bear {int(W.bear_turn[m].sum())}")

    print("\n=== STATE TESTS (every week) ===")
    for s in states:
        print(f"  {s['name'][:44]:44s} {s['state']:7s} weeks {s['weeks']:>3d} | fwd4w {pct(s['mean4'])} up {rate(s['up4'])} (n={s['n4']}) | "
              f"fwd12w {pct(s['mean12'])} up {rate(s['up12'])} (n={s['n12']})")

    print("\n=== EVENT DATES ===")
    for r in rows:
        print(f"  {r['name']}: {', '.join(r['dates']) or '-'}")

    # ---------------- current reading
    print("\n=== CURRENT READING ===")
    last = W.iloc[-1]
    print(f"  Last weekly close {W.index[-1].date()}: ${last.close:,.0f}; MA30 ${last.ma30:,.0f} "
          f"({last.close/last.ma30-1:+.1%}); MA30 slope 4w {last.slope:+,.0f}; stage {int(last.stage) if not np.isnan(last.stage) else '?'}")
    print(f"  Latest daily close {px.index[-1].date()}: ${px.iloc[-1]:,.0f}")
    wk_cal = etf.resample("W-FRI").sum()
    print("  ETF calendar-week net flows (Mon-Fri sessions, US$M): " +
          ", ".join(f"{d.date()} {v/1e6:+,.0f}" for d, v in wk_cal.iloc[-9:].items()))
    cal_streak = streak(np.sign(wk_cal))
    print(f"  ETF calendar-week streak as of {wk_cal.index[-1].date()}: {int(cal_streak.iloc[-1])} "
          f"(as of week ending 2026-12-04: {int(cal_streak.get(pd.Timestamp('2026-12-04'), np.nan))})")
    print(f"  ETF lagged signals at last week: weekly sum ${e_wk.iloc[-1]/1e6:+,.0f}M, z {ez.iloc[-1]:+.2f}, "
          f"20-session ${e20.iloc[-1]/1e6:+,.0f}M, signal-streak {int(est.iloc[-1])}")
    print(f"  ETF sessions since then: " + ", ".join(f"{d.date()} {v/1e6:+,.1f}M" for d, v in etf[etf.index > W.index[-1]].items()))
    print(f"  Exchange: weekly netflow {xnet_wk.iloc[-1]:+,.0f} BTC (z {xz.iloc[-1]:+.2f}); balance {xbal.iloc[-1]:,.0f} BTC, "
          f"4w {xbal4.iloc[-1]:+.2%}, 13w {xbal13.iloc[-1]:+.2%} (z {xb13z.iloc[-1]:+.2f}); streak {int(xst.iloc[-1])}")
    print(f"  Stablecoins USDT+USDC ${ssc.iloc[-1]/1e9:,.1f}B; 4w {g4.iloc[-1]:+.2%} (z {g4z.iloc[-1]:+.2f}); 13w {g13.iloc[-1]:+.2%}")

    events_path = os.path.join(ROOT, "data", "flow_trend_events.json")
    json.dump([{k: (None if isinstance(v, float) and np.isnan(v) else v) for k, v in r.items()} for r in rows],
              open(events_path, "w"), indent=1, default=float)
    print(f"\nVariants tried in total: {len(VARIANTS)}. With ~{len(VARIANTS)} tests, expect ~1 p<0.05 by chance.")


if __name__ == "__main__":
    main()
