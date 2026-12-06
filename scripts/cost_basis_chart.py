#!/usr/bin/env python3
"""Chart: BTC price vs holder cost basis (realized / LTH / STH).

Clean public version of the session cost-basis chart: no personal
amounts, no ladder levels. Data: Binance daily closes, CoinMetrics
realized price (mcap/MVRV/supply), Bitview LTH/STH realized price
(label date = true date + 2d, same convention as interest.py).
Window: last 180 days. Output: charts/cost_basis.png.

Usage: python3 scripts/cost_basis_chart.py
"""
import datetime
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import binance_daily
from interest import coinmetrics
from lth_combos import bitview_series


def main():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import matplotlib.dates as mdates

    days = binance_daily()  # (date, high, low, close)
    end = days[-1][0]
    start = end - datetime.timedelta(days=180)
    px = [(d[0], d[3]) for d in days if d[0] >= start]

    realized = {}
    for row in coinmetrics():
        date = datetime.date.fromisoformat(row["time"][:10])
        try:
            realized[date] = (float(row["CapMrktCurUSD"]) /
                              float(row["CapMVRVCur"])) / float(row["SplyCur"])
        except (KeyError, TypeError, ValueError):
            continue
    lth = bitview_series("lth_realized_price")
    sth = bitview_series("sth_realized_price")

    def series(src):
        pts = sorted((d, v) for d, v in src.items() if start <= d <= end)
        return [p[0] for p in pts], [p[1] for p in pts], pts[-1]

    fig, ax = plt.subplots(figsize=(12, 6.5))
    ax.plot([p[0] for p in px], [p[1] for p in px], color="#1a1a2e",
            lw=1.6, label=f"BTC цена ({px[-1][1]:,.0f}, {px[-1][0]})")
    for src, color, name in [
            (realized, "#d97706", "realized price, средняя стоимость всех монет"),
            (lth, "#15803d", "LTH realized, стоимость долгосрочных"),
            (sth, "#b91c1c", "STH realized, стоимость краткосрочных")]:
        xs, ys, last = series(src)
        ax.plot(xs, ys, color=color, lw=1.4,
                label=f"{name} ({last[1]:,.0f}, {last[0]})")
    low = min(px, key=lambda p: p[1])
    ax.scatter([low[0]], [low[1]], color="red", zorder=5)
    ax.annotate(f"минимум закрытия {low[1]:,.0f}\n{low[0]}",
                xy=low, xytext=(12, -28), textcoords="offset points",
                color="red", fontsize=10)
    ax.set_title("BTC против стоимости держателей: цена ниже LTH и realized")
    ax.set_ylabel("USD")
    ax.grid(alpha=0.25)
    ax.legend(loc="upper left", fontsize=9)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
    fig.tight_layout()
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       "..", "charts", "cost_basis.png")
    fig.savefig(out, dpi=130)
    print("wrote", os.path.normpath(out))


if __name__ == "__main__":
    main()
