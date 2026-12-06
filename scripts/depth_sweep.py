#!/usr/bin/env python3
"""Entry depth decides the deployment method.

Same allocation test as allocation.py, but the episode start anchor is
swept: first close <= anchor * trailing 364-day max close, anchor from
0.80 (-20% from peak) to 0.20 (-80%). For each depth, median value at
+180d (unspent cash counted at par) for: lump sum, DCA 5 weeks,
ladder step -12.5% x5 flat, cost-basis ladder (STH/realized/LTH).

Finding (Dec 2026 run, $100,000 example): at -20..-25% the methods tie;
at -30..-45% ladder / cost-basis levels lead and lump/DCA are
underwater; at -50% and deeper lump and DCA 5w take over (~+19% at
-50%) and the ladder lags because cash stays idle. Deeper still:
at -65% the median is still negative (bear markets continued, n=4);
at -70..-80% gains are huge but n=1-2 (2018 and 2022 bottoms), and
the ladder lags badly (+52% vs +120% at -80%) because cash sits idle.
Episodes at the deep end: n=1-8, treat as indicative.

Also draws net-worth median curves for the -50% anchor (8 episodes,
DCA 5w highlighted as the winner at that depth).

Requires matplotlib for charts; the table prints without it.
Usage: python3 scripts/depth_sweep.py [--total 100000] [--out charts]
       [--today-fall 54]   # red marker: current drawdown from peak, %
"""
import argparse
import os
import statistics as st
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import binance_daily
from allocation import episodes, ladder, dca, score

ANCHORS = [0.80, 0.75, 0.70, 0.65, 0.62, 0.60, 0.55, 0.50, 0.45, 0.40,
           0.35, 0.30, 0.25, 0.20]


def sweep(days, total):
    closes = [d[3] for d in days]
    from charts import _networth_series
    rows = []
    for a in ANCHORS:
        eps = episodes(days, a)
        lump = score(days, eps, lambda i0: (total / closes[i0], total), total)[1]
        dca5 = score(days, eps, lambda i0: dca(days, i0, 5, total), total)[1]
        lad = score(days, eps,
                    lambda i0: ladder(days, i0, 0.125, 5, 1.0, total), total)[1]
        finals = [_networth_series(days, i0, total, "cost-basis",
                                    horizon=180)[0][-1] for i0 in eps]
        cost = st.median(finals) / total - 1
        rows.append({"anchor": a, "fall": round((1 - a) * 100), "n": len(eps),
                     "lump": lump * 100, "dca5w": dca5 * 100,
                     "ladder": lad * 100, "cost": cost * 100})
    return rows


def chart_depth(rows, out, today_fall):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    x = [r["fall"] for r in rows]
    fig, ax = plt.subplots(figsize=(11, 6.5))
    ax.plot(x, [r["lump"] for r in rows], "o-", color="#888888", lw=2.2,
            label="Всё сразу (lump)")
    ax.plot(x, [r["dca5w"] for r in rows], "o-", color="#cc6600", lw=2.2,
            label="DCA 5 недель")
    ax.plot(x, [r["ladder"] for r in rows], "o-", color="#228833", lw=2.2,
            label="Лестница 12.5% × 5")
    ax.plot(x, [r["cost"] for r in rows], "o-", color="#7755aa", lw=2.2,
            label="Уровни стоимости STH/realized/LTH")
    ax.axhline(0, color="black", lw=1)
    ax.axvline(today_fall, color="red", ls="--", lw=1.6)
    ymin = min(min(r[k] for k in ("lump", "dca5w", "ladder", "cost"))
               for r in rows)
    ax.text(today_fall + 0.4, ymin + 2, f"сегодня\n−{today_fall}%",
            color="red", fontsize=12, va="bottom")
    for r in rows:
        ax.annotate(f"n={r['n']}", xy=(r["fall"], 0),
                    xycoords=("data", "axes fraction"),
                    xytext=(0, -34), textcoords="offset points",
                    ha="center", fontsize=10, color="#555555")
    ax.set_xlabel("На сколько биткоин уже упал от годового пика "
                  "в момент старта, %", fontsize=12, labelpad=32)
    ax.set_ylabel("Медианный результат через 180 дней, %", fontsize=12)
    ax.set_title("Как вкладывать 100 000 в зависимости от глубины падения\n"
                 "(эпизоды с 2017 года, медиана, кэш посчитан)", fontsize=14)
    ax.grid(alpha=0.3)
    ax.tick_params(labelsize=12)
    ax.legend(fontsize=12, loc="upper left")
    fig.tight_layout()
    path = os.path.join(out, "depth_vs_method.png")
    fig.savefig(path, dpi=130)
    plt.close(fig)
    print(path)


def chart_networth_minus50(days, out, total):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from charts import _networth_series, _style, METHODS
    eps = episodes(days, 0.50)
    colors = {"lump": "#888888", "dca5w": "#cc6600", "dca10w": "#999999",
              "dca20w": "#bbbbbb", "cost-basis": "#7755aa",
              "mvrv": "#aa88cc", "ladder12.5": "#228833"}
    labels = {"lump": "lump sum", "dca5w": "DCA 5w (winner at -50%)",
              "dca10w": "DCA 10w", "dca20w": "DCA 20w",
              "cost-basis": "cost-basis STH/real/LTH",
              "mvrv": "MVRV bands", "ladder12.5": "ladder 12.5% x5"}
    fig, ax = plt.subplots(figsize=(11, 6.5))
    for method, _l, _c in METHODS:
        curves = [_networth_series(days, i0, total, method,
                                    horizon=180)[0] for i0 in eps]
        med, q1, q3 = [], [], []
        for j in range(181):
            vals = sorted(c[j] for c in curves)
            med.append(st.median(vals))
            q1.append(vals[len(vals) // 4])
            q3.append(vals[3 * len(vals) // 4])
        lw = 2.8 if method == "dca5w" else 1.4
        ax.plot(range(181), med,
                label=f"{labels[method]} (median ${med[-1]:,.0f})",
                color=colors[method], lw=lw)
        if method == "dca5w":
            ax.fill_between(range(181), q1, q3, color=colors[method],
                            alpha=0.15, label="DCA 5w interquartile range")
    ax.axhline(total, color="black", lw=1, ls="--")
    _style(ax, f"Net worth of ${total:,.0f}, {len(eps)} deep-dip episodes "
               f"aligned by days since start\n"
               f"(first close <=50% of 364d max, i.e. -50% from peak; "
               f"today BTC is about -54%)\n"
               f"median curve per method; fees excluded, "
               f"unspent cash at par",
           "net worth, USD")
    ax.set_xlabel("days since episode start", fontsize=11)
    ax.xaxis.set_major_formatter(plt.ScalarFormatter())
    ax.set_xlim(0, 180)
    ax.legend(fontsize=10, loc="lower left", ncol=2)
    fig.tight_layout()
    path = os.path.join(out, "networth_history_minus50.png")
    fig.savefig(path, dpi=130)
    plt.close(fig)
    print(path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--total", type=float, default=100000)
    ap.add_argument("--out", default="charts")
    ap.add_argument("--today-fall", type=int, default=54)
    args = ap.parse_args()
    days = binance_daily()
    rows = sweep(days, args.total)
    print(f"Binance BTCUSDT daily {days[0][0]}..{days[-1][0]}, "
          f"total ${args.total:,.0f}, median value at +180d incl. cash")
    print(f"{'fall':>5s} {'n':>3s} {'lump':>8s} {'DCA 5w':>8s} "
          f"{'ladder':>8s} {'cost-basis':>11s}")
    for r in rows:
        print(f"-{r['fall']:>3d}% {r['n']:>3d} {r['lump']:>+7.1f}% "
              f"{r['dca5w']:>+7.1f}% {r['ladder']:>+7.1f}% "
              f"{r['cost']:>+10.1f}%")
    os.makedirs(args.out, exist_ok=True)
    chart_depth(rows, args.out, args.today_fall)
    chart_networth_minus50(days, args.out, args.total)


if __name__ == "__main__":
    main()
