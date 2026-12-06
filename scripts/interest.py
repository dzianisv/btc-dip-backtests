#!/usr/bin/env python3
"""Interest returned: weekly close in top third + value zone.

Signal: weekly loc > 0.67 AND >=2 of 4 value checks at the Friday close:
  1. MVRV < 1.0                       (CoinMetrics CapMVRVCur)
  2. Puell < 0.5                      (IssTotUSD / 365d MA of IssTotUSD)
  3. supply in profit < 55%           (Bitview supply_in_profit / SplyCur)
  4. price <= 1.10 x realized price   (realized = mcap/MVRV/supply)
Outcome O1: no new low below signal week low in 4 weeks AND close higher
4 weeks later. One signal per run of consecutive qualifying weeks.

Bitview series are label-dated; true date = label - 2 days (calibrated
against CoinMetrics price in the original research).

Usage: python3 scripts/interest.py
"""
import datetime
import json
import os
import statistics as st
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import binance_daily, bitstamp_daily, weekly_bars, _get_json, _cached


def coinmetrics():
    def load():
        rows, url = [], ("https://community-api.coinmetrics.io/v4/timeseries/"
                         "asset-metrics?assets=btc&metrics=CapMVRVCur,"
                         "CapMrktCurUSD,SplyCur,IssTotUSD&frequency=1d&page_size=10000")
        d = _get_json(url)
        return d["data"]
    return _cached("coinmetrics_btc.json", load)


def bitview_supply_in_profit():
    def load():
        return _get_json("https://bitview.space/api/series/supply_in_profit/day1")
    j = _cached("bitview_sip.json", load)
    genesis = datetime.date(2009, 1, 3)
    out = {}
    for i, v in enumerate(j["data"]):
        if v:
            out[genesis + datetime.timedelta(days=i - 2)] = v
    return out


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", choices=["bitstamp", "binance"], default="bitstamp")
    args = ap.parse_args()
    days = bitstamp_daily() if args.source == "bitstamp" else binance_daily()
    closes = [d[3] for d in days]
    lows = [d[2] for d in days]
    wk = weekly_bars(days)

    cm = {}
    iss = []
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
    iss_vals = [v for _, v in iss]
    puell = {}
    for i, (date, _) in enumerate(iss):
        if i >= 364:
            puell[date] = iss_vals[i] / (sum(iss_vals[i - 364:i + 1]) / 365)
    sip = bitview_supply_in_profit()

    def asof(table, date):
        d = date
        for _ in range(10):
            if d in table:
                return table[d]
            d -= datetime.timedelta(days=1)
        return None

    signals, in_run = [], False
    for w in wk:
        fri = w["fri"]
        row = asof(cm, fri)
        p = asof(puell, fri)
        s = asof(sip, fri)
        checks = []
        if row:
            checks.append(row["mvrv"] < 1.0)
            checks.append(w["close"] <= 1.10 * row["realized"])
        if p is not None:
            checks.append(p < 0.5)
        if s is not None and row:
            checks.append(s / row["sply"] < 0.55)
        zone = len(checks) >= 2 and sum(checks) >= 2
        qualifies = w["loc"] > 0.67 and zone
        if qualifies and not in_run:
            signals.append((w, sum(checks), len(checks)))
        in_run = qualifies

    print(f"{args.source} daily {days[0][0]}..{days[-1][0]}")
    print(f"Interest-returned signals (first of each run): n={len(signals)}")
    hits, r72, r30 = [], [], []
    for w, n_true, n_known in signals:
        i = w["i"]
        if i + 28 >= len(days):
            print(f"  {w['fri']} close {w['close']:,.0f} zone {n_true}/{n_known} (no forward data)")
            continue
        o1 = min(lows[i + 1:i + 29]) >= w["lo"] and closes[i + 28] > w["close"]
        hits.append(o1)
        if i + 3 < len(days):
            r72.append(closes[i + 3] / w["close"] - 1)
        if i + 30 < len(days):
            r30.append(closes[i + 30] / w["close"] - 1)
        print(f"  {w['fri']} close {w['close']:,.0f} zone {n_true}/{n_known} "
              f"O1 {'hit' if o1 else 'miss'}")
    if hits:
        print(f"\nO1 (no new low in 4w + higher close): {sum(hits)}/{len(hits)} "
              f"= {st.mean(hits)*100:.1f}%")
    if r72:
        print(f"+72h win rate: {st.mean([r > 0 for r in r72])*100:.1f}% (n={len(r72)})")
    if r30:
        print(f"+30d median: {st.median(r30)*100:+.1f}% (n={len(r30)})")


if __name__ == "__main__":
    main()
