#!/usr/bin/env python3
"""Knife probability table + chart (rounds 11-12, 19).

Week closes in the bottom third of its range (loc < 0.33) while in a
fall (knife gate): probability of a new low within 28 days, by
condition. Numbers are the outputs of scripts/knife.py (run length)
and scripts/knife_conditions.py (round 19 conditions), Binance
2017-2026 first-knife weeks unless stated; re-run those to refresh.

Key distinction: the 87.4% is "a new low prints sometime in 28 days".
In 60 of 87 cases it prints in the first 7 days. Once it has printed,
ANOTHER low in days 8-28 is 47.1% first-in-cluster — a different question
with a different answer. (Dec 13, 2026 correction: the pooled 53.3% /
60.9% double-counted overlapping cases from the same falls; first case
per fall only.)

Usage: python3 scripts/knife_chart.py [--out charts/knife_probabilities.png]
Prints the markdown table, writes the bar chart (needs matplotlib).
"""
import argparse

# (group, condition, probability %, hits, n, median +30d %)
ROWS = [
    ("Без условий", "Первая неделя ножа, Binance", 87.4, 76, 87, +1.9),
    ("Без условий", "Первая неделя ножа, Bitstamp", 83.9, 94, 112, +2.6),
    ("Какая неделя ножа подряд", "2-я неделя серии", 83.3, 20, 24, +2.6),
    ("Какая неделя ножа подряд", "3-я неделя серии", 77.8, 7, 9, -11.8),
    ("Какая неделя ножа подряд", "4-я неделя серии", 100.0, 2, 2, -9.7),
    ("Какая неделя ножа подряд", "5-я и дальше (один эпизод 2022)", 85.7, 6, 7, -26.5),
    ("Глубина падения от пика 364д", "−10…−30%", 87.5, 35, 40, +1.8),
    ("Глубина падения от пика 364д", "−30…−50%", 87.0, 20, 23, +4.7),
    ("Глубина падения от пика 364д", "Глубже −50%", 87.5, 21, 24, +2.0),
    ("Длительность и дешевизна", "Падение идёт 6+ недель", 86.0, 49, 57, +1.9),
    ("Длительность и дешевизна", "Биткоин дешёвый, зона ≥2/4", 77.8, 7, 9, +7.3),
    ("Длительность и дешевизна", "Цена ниже стоимости LTH", 75.0, 6, 8, +8.9),
    ("Минимум уже напечатался", "Ещё один минимум, дни 8–28, первый в каждом падении", 47.1, 8, 17, +7.4),
    ("Минимум уже напечатался", "Ещё один минимум, дни 8–56, первый в каждом падении", 52.9, 9, 17, +7.4),
    ("Минимум уже напечатался", "Глубина <−45% и минимум был, дни 8–28, первый в каждом падении", 37.5, 3, 8, +15.4),
]


def print_table():
    print("| Условие | Вероятность нового минимума | n | Медиана +30д |")
    print("|---|---|---|---|")
    group = None
    for g, cond, p, hits, n, med in ROWS:
        if g != group:
            print(f"| **{g}** |  |  |  |")
            group = g
        print(f"| {cond} | {p:.1f}% ({hits}/{n}) | {n} | {med:+.1f}% |")


def chart(path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    labels = [f"{g}: {c}" if g not in ("Без условий",) else c
              for g, c, *_ in ROWS]
    probs = [r[2] for r in ROWS]
    ns = [r[4] for r in ROWS]
    colors = ["#c0392b" if p >= 75 else "#e67e22" if p >= 60 else "#7f8c8d"
              for p in probs]

    fig, ax = plt.subplots(figsize=(13, 7.5))
    y = range(len(ROWS))[::-1]
    bars = ax.barh(list(y), probs, color=colors, height=0.62)
    for bar, (_, _, p, hits, n, _) in zip(bars, ROWS):
        if n < 20:
            bar.set_hatch("///")
            bar.set_edgecolor("white")
        ax.text(p + 1.2, bar.get_y() + bar.get_height() / 2,
                f"{p:.1f}%  n={n}", va="center", fontsize=9)
    ax.axvline(50, color="black", linestyle="--", linewidth=1)
    ax.text(50, len(ROWS) - 0.3, " 50% — монетка", fontsize=9, va="bottom")
    ax.set_yticks(list(y))
    ax.set_yticklabels(labels, fontsize=9)
    ax.set_xlim(0, 124)
    ax.set_xlabel("Вероятность нового минимума, % случаев", fontsize=10)
    ax.set_title("Неделя в нижней трети при падении (нож):\n"
                 "вероятность нового минимума по условиям, Binance 2017–2026",
                 fontsize=12)
    ax.grid(axis="x", alpha=0.3)
    ax.set_axisbelow(True)
    fig.text(0.01, 0.005,
             "Штриховка — маленькая выборка, n<20. 87.4% — минимум напечатается за 28 дней; "
             "если он уже напечатался в первую неделю,\nещё один минимум в дни 8–28 — 47.1% "
             "первый в каждом падении (37.5% на глубине ниже −45%) — монетка. "
             "Источник: scripts/knife.py, scripts/knife_conditions.py.",
             fontsize=8, color="#555555")
    fig.tight_layout(rect=(0, 0.045, 1, 1))
    fig.savefig(path, dpi=150)
    print(f"wrote {path}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="charts/knife_probabilities.png")
    args = ap.parse_args()
    print_table()
    chart(args.out)
