#!/usr/bin/env python3
"""Signal latency: how much growth does each entry signal miss?

For every entry signal, measured on Binance spot daily closes (UTC):
  missed bounce  entry price vs lowest close of the prior 28 days
                 (growth that already happened before the signal)
  adverse after  lowest close of the next 28 days vs entry
                 (dip still ahead after entry)
  share missed   (entry - prior low) / (max close next 90d - prior low)
  forward        close +30d / +90d vs entry

Signals:
  1. Funding capitulation cross (Binance 8h funding, <0 for >=3 periods
     then >=0; entry = spot hourly close at the cross, funding.py rules)
  2. Weekly close in upper third (loc>0.67) ending a knife episode,
     plain, no value-zone filter (latency.py definition)
  3. Interest returned: loc>0.67 + value zone >=2/4 (interest.py rules,
     Binance sample)
  4. Knife week close itself (first knife week of a run) — buying the
     knife, for contrast
  5. Coinbase premium >0 for 24h streak (premium_volume.py rules;
     entry = Binance hourly close at streak completion)

Entry price is the signal price (hourly close for funding/premium,
Friday close for weekly signals); windows use daily closes around the
signal date. A fire counts only if +90d of daily data exists, so n here
is smaller than in the confidence tables (+30d denominators).

Usage: python3 scripts/signal_latency.py [--chart charts/signal_latency.png]
"""
import argparse
import datetime
import os
import statistics as st
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import binance_daily, weekly_bars

CACHE = Path("~/.cache/btc-dip-backtests").expanduser()


def quantiles(vals):
    vals = sorted(vals)
    q = lambda p: vals[min(len(vals) - 1, int(p * len(vals)))]
    return st.median(vals), q(0.25), q(0.75)


def metrics(days, entries):
    """entries: [(date, entry_price)] -> dict of metric -> [values]."""
    closes = [d[3] for d in days]
    idx = {d[0]: i for i, d in enumerate(days)}
    out = {k: [] for k in ("missed", "adverse", "share", "fwd30", "fwd90")}
    for date, entry in entries:
        i = idx.get(date)
        if i is None or i < 27 or i + 90 >= len(closes):
            continue
        prior_low = min(closes[i - 27:i + 1])
        out["missed"].append(entry / prior_low - 1)
        out["adverse"].append(min(closes[i + 1:i + 29]) / entry - 1)
        top = max(closes[i:i + 91])
        if top > prior_low:
            out["share"].append((entry - prior_low) / (top - prior_low))
        out["fwd30"].append(closes[i + 30] / entry - 1)
        out["fwd90"].append(closes[i + 90] / entry - 1)
    return out


def funding_entries():
    import funding as F
    cache = CACHE
    cache.mkdir(parents=True, exist_ok=True)
    fires = F.find_fires(F.load_funding(cache))["capitulation cross"]
    prices = F.PriceSeries(F.load_binance_hourly(cache))
    out = []
    for ts in fires:
        i = prices.entry_index(ts)
        if i is not None:
            date = datetime.datetime.fromtimestamp(
                prices.ts[i], datetime.timezone.utc).date()
            out.append((date, prices.close[i]))
    return out


def premium_entries():
    import premium_volume as PV
    cache = CACHE
    cache.mkdir(parents=True, exist_ok=True)
    start_ts = int(datetime.datetime(2020, 1, 1,
                                     tzinfo=datetime.timezone.utc).timestamp())
    binance = PV.load_binance_hourly(cache, start_ts)
    coinbase = PV.load_coinbase_hourly(cache, start_ts)
    aligned = [(ts, o, low, close, tb, (coinbase[ts] - close) / close)
               for ts, o, _h, low, close, _v, tb in binance if ts in coinbase]
    out = []
    for i in PV.find_fires(aligned)["premium >0 24h"]:
        ts, _o, _low, close = aligned[i][0], aligned[i][1], aligned[i][2], aligned[i][3]
        date = datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).date()
        out.append((date, close))
    return out


def weekly_entries(days):
    wk = weekly_bars(days)
    knife = [(w["fri"], w["close"]) for w in wk if w["run"] == 1]
    episodes, cur = [], None
    for w in wk:
        if w["run"] >= 1 and cur is None:
            cur = w
        elif cur is not None and (not w["gate"] or w["loc"] > 0.67):
            if w["loc"] > 0.67:
                episodes.append((w["fri"], w["close"]))
            cur = None
    return knife, episodes


def interest_entries(days):
    import interest as I
    wk = weekly_bars(days)
    cm, iss = {}, []
    for row in I.coinmetrics():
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
    puell = {date: iss_vals[i] / (sum(iss_vals[i - 364:i + 1]) / 365)
             for i, (date, _) in enumerate(iss) if i >= 364}
    sip = I.bitview_supply_in_profit()

    def asof(table, date):
        for _ in range(10):
            if date in table:
                return table[date]
            date -= datetime.timedelta(days=1)
        return None

    out, in_run = [], False
    for w in wk:
        row, p, s = asof(cm, w["fri"]), asof(puell, w["fri"]), asof(sip, w["fri"])
        checks = []
        if row:
            checks.append(row["mvrv"] < 1.0)
            checks.append(w["close"] <= 1.10 * row["realized"])
        if p is not None:
            checks.append(p < 0.5)
        if s is not None and row:
            checks.append(s / row["sply"] < 0.55)
        qualifies = w["loc"] > 0.67 and len(checks) >= 2 and sum(checks) >= 2
        if qualifies and not in_run:
            out.append((w["fri"], w["close"]))
        in_run = qualifies
    return out


def chart(results, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    labels = [r[0] for r in results]
    missed = [quantiles(r[1]["missed"]) for r in results]
    adverse = [quantiles(r[1]["adverse"]) for r in results]
    ns = [len(r[1]["missed"]) for r in results]
    y = range(len(labels))
    fig, ax = plt.subplots(figsize=(11, 5.5))
    ax.barh([i + 0.2 for i in y], [m[0] * 100 for m in missed], height=0.38,
            color="#cc6600", label="пропущенный рост: вход vs минимум закрытия за 28 дней до сигнала")
    ax.barh([i - 0.2 for i in y], [a[0] * 100 for a in adverse], height=0.38,
            color="#bb2222", label="просадка после входа: минимум закрытия за 28 дней после vs вход")
    for i, (m, a, n) in enumerate(zip(missed, adverse, ns)):
        ax.plot([m[1] * 100, m[2] * 100], [i + 0.2, i + 0.2], color="black", lw=1.2)
        ax.plot([a[1] * 100, a[2] * 100], [i - 0.2, i - 0.2], color="black", lw=1.2)
        ax.text(m[0] * 100 + 0.6, i + 0.2, f"+{m[0]*100:.1f}%", va="center", fontsize=11)
        ax.text(a[0] * 100 - 0.6, i - 0.2, f"{a[0]*100:.1f}%", va="center",
                ha="right", fontsize=11)
    ax.set_yticks(list(y))
    ax.set_yticklabels([f"{lab} (n={n})" for lab, n in zip(labels, ns)], fontsize=11.5)
    ax.invert_yaxis()
    ax.axvline(0, color="black", lw=1)
    ax.set_xlabel("медиана, %; чёрные отрезки — межквартильный диапазон p25–p75", fontsize=11.5)
    ax.set_title("Сколько роста пропускает сигнал и какая просадка ещё впереди\n"
                 "Binance spot, дневные закрытия UTC; вход по цене сигнала", fontsize=13)
    ax.grid(axis="x", alpha=0.3)
    ax.legend(fontsize=10.5, loc="upper center", bbox_to_anchor=(0.5, -0.14), frameon=False)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    print(f"chart: {path}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--chart", default=None)
    args = ap.parse_args()
    days = binance_daily()
    print(f"Binance BTCUSDT daily {days[0][0]}..{days[-1][0]}")
    knife, turn = weekly_entries(days)
    signals = [
        ("Нож, закрытие недели (контраст)", knife),
        ("Funding капитуляция, кросс", funding_entries()),
        ("Coinbase premium >0, 24ч", premium_entries()),
        ("Неделя в верхней трети после ножа", turn),
        ("Интерес вернулся (+зона ценности)", interest_entries(days)),
    ]
    results = []
    hdr = (f"{'signal':<38} {'n':>5} {'missed med':>11} {'p25':>7} {'p75':>7} "
           f"{'adverse med':>12} {'share med':>10} {'fwd30':>8} {'fwd90':>8}")
    print(hdr)
    print("-" * len(hdr))
    for name, entries in signals:
        m = metrics(days, entries)
        results.append((name, m))
        med, p25, p75 = quantiles(m["missed"])
        adv = quantiles(m["adverse"])[0]
        share = quantiles(m["share"])[0] if m["share"] else float("nan")
        f30 = quantiles(m["fwd30"])[0]
        f90 = quantiles(m["fwd90"])[0]
        print(f"{name:<38} {len(m['missed']):>5} {med*100:>+10.1f}% "
              f"{p25*100:>+6.1f}% {p75*100:>+6.1f}% {adv*100:>+11.1f}% "
              f"{share*100:>9.0f}% {f30*100:>+7.1f}% {f90*100:>+7.1f}%")
    if args.chart:
        chart(results, args.chart)


if __name__ == "__main__":
    main()
