#!/usr/bin/env python3
"""Chart + table: BTC price vs LTH realized price, full history.

How price returned to LTH cost basis in every episode below it.
Price: CoinMetrics implied price (CapMrktCurUSD / SplyCur) from 2010,
with Bitstamp daily closes appended after the last CoinMetrics day.
LTH realized price: Bitview lth_realized_price (label date = true
date + 2d, same convention as interest.py / lth_combos.py).
Realized price: CoinMetrics (mcap / MVRV / supply).

Episode = run of days with close below LTH realized; brief returns
above LTH of up to 60 days do not end an episode (2022 crossed back
for 45 days mid-episode). Duration = calendar days first-to-last
below day; depth = worst close/LTH - 1; return = first close back
above LTH after the last below day.

Output: charts/price_vs_lth_history.png + episode table on stdout.
Usage: python3 scripts/lth_history_chart.py
"""
import datetime
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import bitstamp_daily
from interest import coinmetrics
from lth_combos import bitview_series, realized_by_date

MERGE_GAP_DAYS = 61  # >60 consecutive days above LTH ends an episode


def load():
    px = {}
    for row in coinmetrics():
        try:
            px[datetime.date.fromisoformat(row["time"][:10])] = (
                float(row["CapMrktCurUSD"]) / float(row["SplyCur"]))
        except (KeyError, TypeError, ValueError):
            continue
    last_cm = max(px)
    for d, _h, _l, c in bitstamp_daily():
        if d > last_cm:
            px[d] = c
    lth = bitview_series("lth_realized_price")
    realized = realized_by_date()
    rows = sorted((d, p, lth[d]) for d, p in px.items() if d in lth)
    return rows, realized


def episodes(rows):
    below = [r for r in rows if r[1] < r[2]]
    groups, cur = [], [below[0]]
    for r in below[1:]:
        if (r[0] - cur[-1][0]).days > MERGE_GAP_DAYS:
            groups.append(cur)
            cur = []
        cur.append(r)
    groups.append(cur)
    out = []
    for g in groups:
        start, end = g[0][0], g[-1][0]
        worst = min(g, key=lambda r: r[1] / r[2])
        after = [r for r in rows if r[0] > end]
        out.append(dict(
            start=start, end=end, cal=(end - start).days + 1,
            below_days=len(g), depth=worst[1] / worst[2] - 1,
            worst_date=worst[0], worst_price=worst[1],
            ret=after[0] if after else None))
    return out


def fmt_price(v):
    return f"{v:,.2f}" if v < 100 else f"{v:,.0f}"


def print_table(rows, eps):
    print("| Эпизод ниже LTH | Длительность | Дней ниже | Макс. глубина "
          "| Возврат выше LTH |")
    print("|---|---:|---:|---:|---|")
    for e in eps:
        ret = (f"{e['ret'][0]} по {fmt_price(e['ret'][1])}"
               if e["ret"] else "ещё не вернулся")
        print(f"| {e['start']} — {e['end']} | {e['cal']} дн | "
              f"{e['below_days']} | {e['depth'] * 100:.1f}% "
              f"({e['worst_date']}) | {ret} |")
    d, p, v = rows[-1]
    print(f"\nСейчас {d}: цена {p:,.0f}, LTH {v:,.0f}, "
          f"{(p / v - 1) * 100:.1f}% к LTH.")


def chart(rows, realized, eps):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import matplotlib.ticker as mticker

    fig, ax = plt.subplots(figsize=(14, 7))
    for e in eps:
        ax.axvspan(e["start"], e["end"], color="#dc2626", alpha=0.10)
    ax.plot([r[0] for r in rows], [r[1] for r in rows], color="#1a1a2e",
            lw=1.3, label=f"BTC цена ({rows[-1][1]:,.0f}, {rows[-1][0]})")
    ax.plot([r[0] for r in rows], [r[2] for r in rows], color="#15803d",
            lw=1.5, label=f"LTH realized, стоимость долгосрочных "
                          f"({rows[-1][2]:,.0f})")
    rp = sorted((d, v) for d, v in realized.items()
                if rows[0][0] <= d <= rows[-1][0])
    ax.plot([p[0] for p in rp], [p[1] for p in rp], color="#d97706",
            lw=1.1, alpha=0.85,
            label=f"realized price, средняя стоимость всех монет "
                  f"({rp[-1][1]:,.0f}, {rp[-1][0]})")
    offsets = [(10, 55), (10, 70), (10, 60), (-190, 30), (-190, -70)]
    for e, (dx, dy) in zip(eps, offsets):
        ret = (f"возврат {e['ret'][0]} по {fmt_price(e['ret'][1])}"
               if e["ret"] else "ещё не вернулся")
        ax.annotate(
            f"{e['start']} — {e['end']}\n{e['cal']} дн, глубина "
            f"{e['depth'] * 100:.0f}%\n{ret}",
            xy=(e["worst_date"], e["worst_price"]),
            xytext=(dx, dy), textcoords="offset points", fontsize=9,
            color="#991b1b",
            arrowprops=dict(arrowstyle="-", color="#991b1b", lw=0.8))
        ax.scatter([e["worst_date"]], [e["worst_price"]],
                   color="#dc2626", s=22, zorder=5)
    ax.set_yscale("log")
    ax.set_ylim(0.05, 400000)
    ax.yaxis.set_major_formatter(
        mticker.FuncFormatter(lambda v, _p: f"{v:,.0f}"))
    ax.set_title("BTC против LTH realized: вся история возвратов "
                 "к стоимости долгосрочных держателей\n"
                 "красные полосы — цена ниже LTH (краткие возвраты "
                 "до 60 дней эпизод не заканчивают)")
    ax.set_ylabel("USD, лог. шкала")
    ax.grid(alpha=0.25, which="both")
    ax.legend(loc="upper left", fontsize=9)
    fig.tight_layout()
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       "..", "charts", "price_vs_lth_history.png")
    fig.savefig(out, dpi=130)
    print("wrote", os.path.normpath(out))


def main():
    rows, realized = load()
    eps = episodes(rows)
    print_table(rows, eps)
    chart(rows, realized, eps)


if __name__ == "__main__":
    main()
