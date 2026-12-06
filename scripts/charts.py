#!/usr/bin/env python3
"""Per-hypothesis audit charts. Each chart: price history over years,
every signal case marked and colored by outcome, n and headline rate
printed on the chart.

Requires matplotlib (pip install matplotlib). Data: same keyless sources
and caches as the backtest scripts.

Usage: python3 scripts/charts.py [--out charts]
"""
import argparse
import datetime
import os
import statistics as st
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt

from common import binance_daily, bitstamp_daily, weekly_bars


def _style(ax, title, ylabel):
    ax.set_title(title, fontsize=13)
    ax.set_ylabel(ylabel, fontsize=11)
    ax.grid(alpha=0.3, which="both")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax.tick_params(labelsize=10)


def chart_knife(out):
    days = bitstamp_daily()
    closes = [d[3] for d in days]
    lows = [d[2] for d in days]
    wk = weekly_bars(days)
    knife = [w for w in wk if w["run"] >= 1 and w["i"] + 28 < len(days)]
    firsts = [w for w in knife if w["run"] == 1]
    rate = st.mean([min(lows[w["i"] + 1:w["i"] + 29]) < w["lo"] for w in firsts]) * 100
    fig, ax = plt.subplots(figsize=(11, 6))
    ax.plot([d[0] for d in days], closes, color="#999999", lw=0.8, label="BTC/USD close (Bitstamp)")
    for w in knife:
        hit = min(lows[w["i"] + 1:w["i"] + 29]) < w["lo"]
        ax.scatter([w["fri"]], [w["close"]], s=28 + 14 * min(w["run"], 5),
                   color="#bb2222" if hit else "#228833",
                   edgecolors="white", linewidths=0.4, zorder=5)
    ax.scatter([], [], color="#bb2222", label="new low within 28d")
    ax.scatter([], [], color="#228833", label="no new low")
    ax.set_yscale("log")
    _style(ax, f"Knife weeks (loc<0.33 in drawdown gate), Bitstamp 2014-2026\n"
               f"first week of run: new low in 28d {rate:.1f}% (n={len(firsts)}); "
               f"all knife weeks n={len(knife)}, marker size = run length",
           "BTC/USD (log)")
    ax.legend(fontsize=10, loc="upper left")
    fig.tight_layout()
    fig.savefig(os.path.join(out, "knife.png"), dpi=130)
    plt.close(fig)
    print("knife.png")


def chart_knife_run_length(out):
    """New-low rate by run length k (Binance), with the single-episode
    caveat for k>=5 printed on the chart."""
    def run_stats(days):
        closes = [d[3] for d in days]
        lows = [d[2] for d in days]
        wk = weekly_bars(days)
        rows = []
        for k in [1, 2, 3, 4, 5]:
            sel = [w for w in wk
                   if (w["run"] == k if k < 5 else w["run"] >= 5)
                   and w["i"] + 28 < len(days)]
            rate = st.mean([min(lows[w["i"] + 1:w["i"] + 29]) < w["lo"]
                            for w in sel]) * 100
            med30 = st.median([closes[w["i"] + 30] / w["close"] - 1
                               for w in sel]) * 100
            rows.append((k, len(sel), rate, med30,
                         [str(w["fri"]) for w in sel]))
        total = sum(r[1] for r in rows)
        return rows, total

    rows, total_bn = run_stats(binance_daily())
    rows_bs, total_bs = run_stats(bitstamp_daily())
    labels = ["1-я\nнеделя", "2-я", "3-я", "4-я", "5-я и\nдальше"]
    fig, ax = plt.subplots(figsize=(10, 6))
    ax.bar(labels, [r[2] for r in rows],
           color=["#cc6600" if r[0] == 5 else "#888888" for r in rows],
           width=0.55)
    for i, r in enumerate(rows):
        ax.text(i, r[2] + 2, f"{r[2]:.0f}%\nn={r[1]}", ha="center", fontsize=12)
    ax.set_ylim(0, 118)
    ax.set_ylabel("Новый минимум в следующие 28 дней, % случаев", fontsize=12)
    ax.set_title("Падающий нож по номеру недели подряд: вероятность нового "
                 "минимума не падает\n(неделя закрылась в нижней трети "
                 "диапазона; Binance, 2017-2026)", fontsize=13)
    ax.grid(axis="y", alpha=0.3)
    ax.tick_params(labelsize=12)
    ax2 = ax.twinx()
    ax2.plot(labels, [r[3] for r in rows], "o-", color="#bb2222", lw=2.2)
    for i, r in enumerate(rows):
        ax2.text(i, r[3] + 3, f"{r[3]:+.1f}%", ha="center", fontsize=11,
                 color="#bb2222")
    ax2.set_ylabel("Медианная цена через 30 дней, % (красная линия)",
                   fontsize=12, color="#bb2222")
    ax2.set_ylim(-45, 30)
    k5_dates = rows[4][4]
    fig.text(0.5, 0.01,
             f"Осторожно с правым столбцом: все {rows[4][1]} недель k>=5 —\n"
             f"один эпизод, {k5_dates[0]}..{k5_dates[-1]} (обвал Terra),\n"
             f"не независимые случаи. Bitstamp 2014-2026: всего {total_bs} "
             f"недель ножа,\nk>=5 всего n={rows_bs[4][1]}. Твёрдая статистика — "
             f"первая неделя\n(n={rows[0][1]} Binance, n={rows_bs[0][1]} Bitstamp).",
             ha="center", fontsize=10.5,
             bbox=dict(facecolor="#fff8e6", edgecolor="#cc6600"))
    fig.tight_layout(rect=[0, 0.14, 1, 1])
    fig.savefig(os.path.join(out, "knife_run_length.png"), dpi=130)
    plt.close(fig)
    print("knife_run_length.png")


def chart_interest(out):
    # Reuse interest.py logic via subprocess-free import
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "interest", os.path.join(os.path.dirname(os.path.abspath(__file__)), "interest.py"))
    # interest.py runs argparse in main only; replicate signal detection here
    from interest import coinmetrics, bitview_supply_in_profit
    days = bitstamp_daily()
    closes = [d[3] for d in days]
    lows = [d[2] for d in days]
    wk = weekly_bars(days)
    cm, iss = {}, []
    for row in coinmetrics():
        date = datetime.date.fromisoformat(row["time"][:10])
        try:
            mvrv = float(row["CapMVRVCur"]); mcap = float(row["CapMrktCurUSD"])
            sply = float(row["SplyCur"]); iss_usd = float(row["IssTotUSD"])
        except (KeyError, TypeError, ValueError):
            continue
        iss.append((date, iss_usd))
        cm[date] = dict(mvrv=mvrv, sply=sply, realized=(mcap / mvrv) / sply)
    iss.sort()
    iss_vals = [v for _, v in iss]
    puell = {iss[i][0]: iss_vals[i] / (sum(iss_vals[i - 364:i + 1]) / 365)
             for i in range(364, len(iss))}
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
        row, p, s = asof(cm, w["fri"]), asof(puell, w["fri"]), asof(sip, w["fri"])
        checks = []
        if row:
            checks += [row["mvrv"] < 1.0, w["close"] <= 1.10 * row["realized"]]
        if p is not None:
            checks.append(p < 0.5)
        if s is not None and row:
            checks.append(s / row["sply"] < 0.55)
        qualifies = w["loc"] > 0.67 and len(checks) >= 2 and sum(checks) >= 2
        if qualifies and not in_run:
            signals.append((w, sum(checks)))
        in_run = qualifies

    fig, (ax, ax2) = plt.subplots(2, 1, figsize=(11, 8), sharex=True,
                                  gridspec_kw={"height_ratios": [3, 1]})
    ax.plot([d[0] for d in days], closes, color="#999999", lw=0.8, label="BTC/USD close (Bitstamp)")
    realized = [(d, cm[d]["realized"]) for d in sorted(cm) if d >= days[0][0]]
    ax.plot([d for d, _ in realized], [v for _, v in realized],
            color="#cc6600", lw=1.2, label="realized price (CoinMetrics)")
    hits = 0
    for w, n_true in signals:
        i = w["i"]
        if i + 28 >= len(days):
            continue
        o1 = min(lows[i + 1:i + 29]) >= w["lo"] and closes[i + 28] > w["close"]
        hits += o1
        ax.scatter([w["fri"]], [w["close"]], s=110, marker="^",
                   color="#228833" if o1 else "#bb2222",
                   edgecolors="white", linewidths=0.5, zorder=5)
        ax.annotate(f"{n_true}/4", (w["fri"], w["close"]), fontsize=8,
                    textcoords="offset points", xytext=(4, 6))
    n = len([1 for w, _ in signals if w["i"] + 28 < len(days)])
    ax.set_yscale("log")
    _style(ax, f"Interest returned (loc>0.67 + value zone >=2/4), Bitstamp 2014-2026\n"
               f"O1 no-new-low-4w + higher close: {hits}/{n} = {hits/n*100:.1f}%; "
               f"label = zone checks true", "BTC/USD (log)")
    ax.legend(fontsize=10, loc="upper left")
    mvrv_series = [(d, cm[d]["mvrv"]) for d in sorted(cm) if d >= days[0][0]]
    ax2.plot([d for d, _ in mvrv_series], [v for _, v in mvrv_series], color="#3355aa", lw=1)
    ax2.axhline(1.0, color="#bb2222", ls="--", lw=1)
    _style(ax2, "", "MVRV")
    ax2.set_ylim(0, 5)
    fig.tight_layout()
    fig.savefig(os.path.join(out, "interest.png"), dpi=130)
    plt.close(fig)
    print("interest.png")


def chart_allocation(out, total=100000):
    from allocation import episodes, ladder, dca, cost_basis_ladder, mvrv_ladder
    days = binance_daily()
    closes = [d[3] for d in days]
    eps = episodes(days, 0.62)
    strategies = {
        "lump": lambda i0: (total / closes[i0], total),
        "ladder 12.5% x5": lambda i0: ladder(days, i0, 0.125, 5, 1.0, total),
        "ladder 10% grow": lambda i0: ladder(days, i0, 0.10, 5, 1.25, total),
        "cost-basis STH/real/LTH": lambda i0: cost_basis_ladder(days, i0, total),
        "MVRV bands": lambda i0: mvrv_ladder(days, i0, total),
        "DCA 10w": lambda i0: dca(days, i0, 10, total),
    }
    fig, (ax, ax2) = plt.subplots(2, 1, figsize=(11, 9),
                                  gridspec_kw={"height_ratios": [2, 3]})
    ax.plot([d[0] for d in days], closes, color="#999999", lw=0.8,
            label="BTCUSDT close (Binance)")
    for i0 in eps:
        ax.axvline(days[i0][0], color="#3355aa", alpha=0.5, lw=1)
        ax.annotate(f"{days[i0][0]}\n{closes[i0]:,.0f}", (days[i0][0], closes[i0]),
                    fontsize=8, rotation=90, textcoords="offset points", xytext=(2, 8))
    ax.set_yscale("log")
    _style(ax, f"Allocation episodes: first close <=62% of 364d max (n={len(eps)}), "
               f"Binance 2017-2026", "BTCUSDT (log)")
    ax.legend(fontsize=10, loc="upper left")

    labels = list(strategies)
    for j, name in enumerate(labels):
        vals, deps = [], []
        for i0 in eps:
            btc, spent = strategies[name](i0)
            vals.append(btc * closes[i0 + 180] + total - spent)
            deps.append(spent)
        ax2.scatter([j] * len(vals), vals, s=70, alpha=0.75)
        med = st.median(vals)
        ax2.plot([j - 0.3, j + 0.3], [med, med], color="black", lw=3)
        ax2.text(j, med + 6000, f"median ${med:,.0f}\n({(med/total-1)*100:+.1f}%)\n"
                                f"deployed ${st.median(deps):,.0f}",
                 ha="center", fontsize=10)
    ax2.axhline(total, color="black", lw=1)
    _style(ax2, f"Value of ${total:,.0f} after 180 days per episode (incl. unspent cash), "
                f"each dot = one episode", "USD")
    ax2.set_xticks(range(len(labels)))
    ax2.set_xticklabels(labels, fontsize=11)
    fig.tight_layout()
    fig.savefig(os.path.join(out, "allocation.png"), dpi=130)
    plt.close(fig)
    print("allocation.png")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="charts")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    chart_knife(args.out)
    chart_knife_run_length(args.out)
    chart_interest(args.out)
    chart_allocation(args.out)
    chart_networth_current(args.out)
    chart_networth_history(args.out)
    chart_funding(args.out)
    chart_premium(args.out)
    chart_volume(args.out)




def _networth_series(days, i0, total, method, horizon=180):
    """Daily net worth (BTC held x close + unspent cash) and fill events
    [(day_offset, amount)] for one deployment method from episode start i0."""
    from allocation import _cost_series
    closes = [d[3] for d in days]
    lows = [d[2] for d in days]
    end = min(i0 + horizon, len(days) - 1)
    fills = []  # (index, amount, price)
    if method == "lump":
        fills = [(i0, total, closes[i0])]
    elif method == "ladder12.5":
        for k in range(5):
            lvl = closes[i0] * (1 - 0.125) ** k
            hit = next((i for i in range(i0, end + 1) if lows[i] <= lvl), None)
            if hit is not None:
                fills.append((hit, total / 5, lvl))
    elif method.startswith("dca"):
        weeks = int(method[3:-1])
        for k in range(weeks):
            i = i0 + 7 * k
            if i <= end:
                fills.append((i, total / weeks, closes[i]))
    elif method == "cost-basis":
        series = _cost_series()
        for key in ("sth", "realized", "lth"):
            for i in range(i0, end + 1):
                lvl = (series.get(days[i][0]) or {}).get(key)
                if lvl and lows[i] <= lvl:
                    fills.append((i, total / 3, min(lvl, closes[i])))
                    break
    elif method == "mvrv":
        series = _cost_series()
        for band in (1.0, 0.9, 0.8, 0.7):
            for i in range(i0, end + 1):
                mvrv = (series.get(days[i][0]) or {}).get("mvrv")
                if mvrv is not None and mvrv <= band:
                    fills.append((i, total / 4, closes[i]))
                    break
    fills.sort()
    curve, btc, cash, fi = [], 0.0, total, 0
    events = []
    for i in range(i0, end + 1):
        while fi < len(fills) and fills[fi][0] == i:
            _, amt, price = fills[fi]
            btc += amt / price
            cash -= amt
            events.append((i - i0, amt))
            fi += 1
        curve.append(btc * closes[i] + cash)
    return curve, events


METHODS = [("lump", "lump sum", "#888888"),
           ("dca5w", "DCA 5w", "#aaaaaa"),
           ("dca10w", "DCA 10w", "#999999"),
           ("dca20w", "DCA 20w", "#bbbbbb"),
           ("cost-basis", "cost-basis STH/real/LTH (winner)", "#cc6600"),
           ("mvrv", "MVRV bands", "#7755aa"),
           ("ladder12.5", "ladder 12.5% x5", "#228833")]


def chart_networth_current(out, total=100000):
    days = binance_daily()
    closes = [d[3] for d in days]
    # Current episode: first close <= 60,000 in Nov 2026
    i0 = next(i for i, d in enumerate(days)
              if d[0] >= datetime.date(2026, 11, 1) and closes[i] <= 60000)
    fig, ax = plt.subplots(figsize=(11, 6.5))
    for method, label, color in METHODS:
        curve, events = _networth_series(days, i0, total, method,
                                         horizon=len(days) - 1 - i0)
        xs = [days[i0 + j][0] for j in range(len(curve))]
        lw = 2.6 if method == "cost-basis" else 1.4
        ax.plot(xs, curve, label=label, color=color, lw=lw)
        for off, amt in events:
            ax.scatter([days[i0 + off][0]], [curve[off]], color=color, s=42,
                       edgecolors="white", linewidths=0.5, zorder=5)
            if method == "cost-basis":
                ax.annotate(f"${amt:,.0f}", (days[i0 + off][0], curve[off]),
                            fontsize=9, textcoords="offset points", xytext=(4, 6))
    ax.axhline(total, color="black", lw=1, ls="--")
    _style(ax, f"Net worth of ${total:,.0f} deployed from first close <=60,000 "
               f"({days[i0][0]}, close {closes[i0]:,.0f}) to {days[-1][0]}\n"
               f"dots = tranche deployments; fees excluded, unspent cash at par",
           "net worth, USD")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
    ax.legend(fontsize=10, loc="lower left", ncol=2)
    fig.tight_layout()
    fig.savefig(os.path.join(out, "networth_current.png"), dpi=130)
    plt.close(fig)
    print("networth_current.png")


def chart_networth_history(out, total=100000):
    from allocation import episodes
    days = binance_daily()
    eps = episodes(days, 0.62)
    fig, ax = plt.subplots(figsize=(11, 6.5))
    for method, label, color in METHODS:
        curves = []
        for i0 in eps:
            curve, _ = _networth_series(days, i0, total, method, horizon=180)
            curves.append(curve)
        med, q1, q3 = [], [], []
        for j in range(181):
            vals = sorted(c[j] for c in curves)
            med.append(st.median(vals))
            q1.append(vals[len(vals) // 4])
            q3.append(vals[3 * len(vals) // 4])
        lw = 2.6 if method == "cost-basis" else 1.4
        ax.plot(range(181), med, label=f"{label} (median ${med[-1]:,.0f})",
                color=color, lw=lw)
        if method == "cost-basis":
            ax.fill_between(range(181), q1, q3, color=color, alpha=0.15,
                            label="cost-basis interquartile range")
    ax.axhline(total, color="black", lw=1, ls="--")
    _style(ax, f"Net worth of ${total:,.0f}, {len(eps)} dip episodes aligned by days "
               f"since start (first close <=62% of 364d max)\n"
               f"median curve per method; fees excluded, unspent cash at par",
           "net worth, USD")
    ax.set_xlabel("days since episode start", fontsize=11)
    ax.xaxis.set_major_formatter(plt.ScalarFormatter())
    ax.legend(fontsize=10, loc="lower left", ncol=2)
    fig.tight_layout()
    fig.savefig(os.path.join(out, "networth_history.png"), dpi=130)
    plt.close(fig)
    print("networth_history.png")



# ---------------------------------------------------------------------------
# Funding / premium / volume (hourly data via funding.py, premium_volume.py)
# ---------------------------------------------------------------------------

def _hourly():
    import funding as F
    import premium_volume as PV
    from pathlib import Path
    cache = Path("~/.cache/btc-dip-backtests").expanduser()
    cache.mkdir(parents=True, exist_ok=True)
    start_ts = int(datetime.datetime(2020, 1, 1, tzinfo=datetime.timezone.utc).timestamp())
    binance = PV.load_binance_hourly(cache, start_ts)
    coinbase = PV.load_coinbase_hourly(cache, start_ts)
    aligned = []
    for ts, o, _h, low, close, _vol, tb in binance:
        cb = coinbase.get(ts)
        if cb is not None:
            aligned.append((ts, o, low, close, tb, (cb - close) / close))
    return F, PV, cache, binance, aligned


def _strict_b(i, aligned, bindex, blow, bclose):
    """No new 72h low in next 72h AND +72h close above entry (variant B)."""
    ts = aligned[i][0]
    j = bindex.get(ts)
    if j is None or j + 72 >= len(blow) or j - 71 < 0:
        return None
    ref = min(blow[j - 71:j + 1])
    return min(blow[j + 1:j + 73]) >= ref and bclose[j + 72] > bclose[j]


def chart_funding(out):
    F, PV, cache, binance, aligned = _hourly()
    funding = F.load_funding(cache)
    prices = F.PriceSeries(binance)
    fires = F.find_fires(funding)["capitulation cross"]
    wins, losses = [], []
    for ts in fires:
        i = prices.entry_index(ts)
        if i is None:
            continue
        r = prices.forward_return(i, 30 * 24)
        if r is None:
            continue
        (wins if r > 0 else losses).append((ts, prices.close[i]))
    daily = {}
    for ts, o, h, l, c, v, tb in binance:
        daily[ts // 86400 * 86400] = c
    dx = [datetime.datetime.fromtimestamp(t, datetime.timezone.utc) for t in sorted(daily)]
    dy = [daily[t] for t in sorted(daily)]
    fig, (ax, ax2) = plt.subplots(2, 1, figsize=(13, 7.5), sharex=True,
                                  gridspec_kw={"height_ratios": [3, 2]})
    ax.plot(dx, dy, color="#888888", lw=0.9, label="BTC/USDT daily close (Binance)")
    for pts, color, lab in ((wins, "#1a9850", f"+30d up ({len(wins)})"),
                            (losses, "#d73027", f"+30d down ({len(losses)})")):
        ax.scatter([datetime.datetime.fromtimestamp(t, datetime.timezone.utc) for t, _ in pts],
                   [p for _, p in pts], s=42, color=color, zorder=5,
                   edgecolors="white", linewidths=0.5, label=lab)
    ax.set_yscale("log")
    ax.set_ylabel("BTC price, USD (log)")
    n = len(wins) + len(losses)
    ax.set_title("Hypothesis: funding capitulation cross (>=3 negative 8h periods, "
                 "then >=0) precedes a rise\n"
                 f"win +30d: {len(wins)}/{n} = {len(wins)/n:.1%} "
                 f"(base rate 55.2%, n=7,502)   |   Binance perp funding + spot, 2020-2026",
                 fontsize=11)
    ax.legend(loc="upper left", fontsize=9)
    ax.grid(alpha=0.25, which="both")
    fx = [datetime.datetime.fromtimestamp(t, datetime.timezone.utc) for t, _ in funding]
    fy = [max(-0.1, min(0.1, r * 100)) for _, r in funding]
    ax2.plot(fx, fy, color="#4575b4", lw=0.5)
    ax2.axhline(0, color="black", lw=0.8)
    ax2.axhline(0.01, color="#d73027", ls="--", lw=0.9,
                label="baseline +0.01%/8h")
    ax2.scatter([datetime.datetime.fromtimestamp(t, datetime.timezone.utc) for t, _ in wins + losses],
                [0] * n, s=26, color="#fdae61", zorder=5,
                edgecolors="black", linewidths=0.4, label="capitulation cross")
    ax2.set_ylabel("funding rate, %/8h (clipped at +/-0.1)")
    ax2.set_xlabel("year")
    ax2.legend(loc="upper left", fontsize=9)
    ax2.grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(os.path.join(out, "funding.png"), dpi=130)
    plt.close(fig)
    print("funding.png", len(wins), "/", n)


def _premium_volume_chart(out, rule, fname, title, bottom):
    F, PV, cache, binance, aligned = _hourly()
    fires = PV.find_fires(aligned)[rule]
    bindex = {c[0]: i for i, c in enumerate(binance)}
    blow = [c[3] for c in binance]
    bclose = [c[4] for c in binance]
    wins, losses = [], []
    for i in fires:
        ok = _strict_b(i, aligned, bindex, blow, bclose)
        if ok is None:
            continue
        (wins if ok else losses).append((aligned[i][0], aligned[i][3]))
    daily = {}
    for ts, o, low, close, tb, prem in aligned:
        daily[ts // 86400 * 86400] = close
    dx = [datetime.datetime.fromtimestamp(t, datetime.timezone.utc) for t in sorted(daily)]
    dy = [daily[t] for t in sorted(daily)]
    fig, (ax, ax2) = plt.subplots(2, 1, figsize=(13, 7.5), sharex=True,
                                  gridspec_kw={"height_ratios": [3, 2]})
    ax.plot(dx, dy, color="#888888", lw=0.9, label="BTC/USDT daily close (Binance)")
    for pts, color, lab in ((wins, "#1a9850", f"strict reversal B ({len(wins)})"),
                            (losses, "#d73027", f"failed ({len(losses)})")):
        ax.scatter([datetime.datetime.fromtimestamp(t, datetime.timezone.utc) for t, _ in pts],
                   [p for _, p in pts], s=16, color=color, zorder=5,
                   alpha=0.75, label=lab)
    ax.set_yscale("log")
    ax.set_ylabel("BTC price, USD (log)")
    n = len(wins) + len(losses)
    ax.set_title(title + f"\nstrict reversal B (no new 72h low + close up at +72h): "
                 f"{len(wins)}/{n} = {len(wins)/n:.1%}   |   hourly, 2020-2026",
                 fontsize=11)
    ax.legend(loc="upper left", fontsize=9)
    ax.grid(alpha=0.25, which="both")
    if bottom == "premium":
        agg = {}
        for ts, o, low, close, tb, prem in aligned:
            agg.setdefault(ts // 86400 * 86400, []).append(prem * 100)
        bx = [datetime.datetime.fromtimestamp(t, datetime.timezone.utc) for t in sorted(agg)]
        by = [sum(agg[t]) / len(agg[t]) for t in sorted(agg)]
        ax2.plot(bx, by, color="#4575b4", lw=0.7)
        ax2.axhline(0, color="black", lw=0.8)
        ax2.set_ylabel("Coinbase premium, % (daily mean)")
    else:
        agg = {}
        for ts, o, low, close, tb, prem in aligned:
            agg[ts // 86400 * 86400] = agg.get(ts // 86400 * 86400, 0) + tb
        bx = [datetime.datetime.fromtimestamp(t, datetime.timezone.utc) for t in sorted(agg)]
        by = [agg[t] for t in sorted(agg)]
        ax2.bar(bx, by, width=1.0, color="#4575b4")
        ax2.set_ylabel("taker-buy volume, BTC/day (Binance)")
    ax2.set_xlabel("year")
    ax2.grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(os.path.join(out, fname), dpi=130)
    plt.close(fig)
    print(fname, len(wins), "/", n)


def chart_premium(out):
    _premium_volume_chart(
        out, "premium >0 24h", "premium.png",
        "Hypothesis: Coinbase premium > 0 for 24h in a row marks a reversal",
        "premium")


def chart_volume(out):
    _premium_volume_chart(
        out, "volume spike 2x x2h", "volume.png",
        "Hypothesis: taker-buy volume > 2x 24h mean, 2 hours in a row, "
        "green closes, marks a reversal",
        "volume")


if __name__ == "__main__":
    main()
