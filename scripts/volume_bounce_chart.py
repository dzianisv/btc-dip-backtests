#!/usr/bin/env python3
"""Hourly Binance taker-buy volume around the Dec 2026 bounce.

Data: Binance vision host BTCUSDT 1h klines; field 9 is taker-buy
base volume (BTC). For each completed hour, baseline is the mean
taker-buy volume of the previous 24 completed hours. The live rule
fires when volume > 2x baseline and the hour closes up.

Window printed/charted: 2026-12-04 00:00 UTC to the last completed
hour available when run (capped at 2026-12-07 23:00 UTC).
Output: ~/workspace/your_files/btc-volume-dec4-7.png by default.
"""
import argparse
import datetime as dt
import json
import os
import statistics
import urllib.parse
import urllib.request

UTC = dt.timezone.utc
BKK = dt.timezone(dt.timedelta(hours=7))
START = dt.datetime(2026, 12, 4, tzinfo=UTC)
END_CAP = dt.datetime(2026, 12, 8, tzinfo=UTC)


def fetch():
    # Extra 24h before START for the baseline.
    start = START - dt.timedelta(hours=24)
    params = urllib.parse.urlencode({
        "symbol": "BTCUSDT", "interval": "1h", "limit": 1000,
        "startTime": int(start.timestamp() * 1000),
        "endTime": int(END_CAP.timestamp() * 1000),
    })
    url = "https://data-api.binance.vision/api/v3/klines?" + params
    req = urllib.request.Request(
        url, headers={"User-Agent": "btc-dip-backtests/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        raw = json.load(r)
    rows = []
    now = dt.datetime.now(UTC)
    for k in raw:
        t = dt.datetime.fromtimestamp(k[0] / 1000, UTC)
        if t + dt.timedelta(hours=1) > now:
            continue  # in-progress hour
        rows.append({
            "t": t, "open": float(k[1]), "high": float(k[2]),
            "low": float(k[3]), "close": float(k[4]),
            "buy": float(k[9]),
        })
    for i, row in enumerate(rows):
        if i >= 24:
            row["baseline"] = statistics.fmean(
                r["buy"] for r in rows[i - 24:i])
            row["multiple"] = row["buy"] / row["baseline"]
            row["up"] = row["close"] > row["open"]
            row["fires"] = row["multiple"] > 2.0 and row["up"]
    return [r for r in rows if r["t"] >= START and "multiple" in r]


def fmt(row):
    return (f"{row['t']:%Y-%m-%d %H:%M} UTC | "
            f"{row['t'].astimezone(BKK):%Y-%m-%d %H:%M} Bangkok | "
            f"buy {row['buy']:,.1f} BTC | baseline "
            f"{row['baseline']:,.1f} | {row['multiple']:.2f}x | "
            f"open {row['open']:,.0f} close {row['close']:,.0f} "
            f"low {row['low']:,.0f} | up={row['up']} fires={row['fires']}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.expanduser(
        "~/workspace/your_files/btc-volume-dec4-7.png"))
    args = ap.parse_args()
    rows = fetch()
    low = min(rows, key=lambda r: r["low"])
    first45 = next((r for r in rows
                    if r["t"] >= low["t"] and r["close"] >= 45000), None)
    print(f"hours {rows[0]['t']} .. {rows[-1]['t']} n={len(rows)}")
    print("lowest hour:", fmt(low))
    if first45:
        print("first close >=45000 after low:", fmt(first45))
    for threshold in (2.0, 1.5):
        hits = [r for r in rows if r["multiple"] > threshold]
        print(f"\n> {threshold}x: {len(hits)} hours "
              f"({sum(r['up'] for r in hits)} up-close, "
              f"{sum(r['fires'] for r in hits)} fire live rule)")
        for r in hits:
            print(fmt(r))
    if first45:
        bounce = [r for r in rows if low["t"] <= r["t"] <= first45["t"]]
        for threshold in (2.0, 1.5):
            hits = [r for r in bounce if r["multiple"] > threshold]
            print(f"bounce low->first45 >{threshold}x: {len(hits)}")
            for r in hits:
                print("  " + fmt(r))

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import matplotlib.dates as mdates

    times = [r["t"] for r in rows]
    colors = ["#dc2626" if r["fires"] else
              "#f59e0b" if r["multiple"] > 1.5 else "#64748b"
              for r in rows]
    fig, ax = plt.subplots(figsize=(14, 7))
    ax.bar(times, [r["buy"] for r in rows], width=0.035,
           color=colors, label="taker-buy объём, BTC/час")
    ax.plot(times, [2 * r["baseline"] for r in rows], color="#dc2626",
            lw=1.6, label="порог 2× среднего за предыдущие 24ч")
    ax.plot(times, [1.5 * r["baseline"] for r in rows], color="#f59e0b",
            lw=1.1, ls="--", label="1,5× среднего за предыдущие 24ч")
    ax.set_ylabel("Покупки taker-buy, BTC за час")
    ax.grid(axis="y", alpha=0.25)
    ax2 = ax.twinx()
    ax2.plot(times, [r["close"] for r in rows], color="#111827", lw=1.8,
             label="цена закрытия часа, USD")
    ax2.set_ylabel("BTC цена закрытия, USD")
    for r in rows:
        if r["fires"]:
            ax.annotate(f"{r['multiple']:.2f}×\n{r['t']:%d %b %H:%M} UTC",
                        xy=(r["t"], r["buy"]), xytext=(0, 10),
                        textcoords="offset points", ha="center",
                        color="#dc2626", fontsize=9, fontweight="bold")
    ax.annotate(f"минимум {low['low']:,.0f}\n{low['t']:%d %b %H:%M} UTC",
                xy=(low["t"], low["buy"]), xytext=(-70, 55),
                textcoords="offset points", color="#111827", fontsize=9,
                arrowprops={"arrowstyle": "->", "color": "#111827"})
    ax.set_title("BTC 4–7 декабря 2026: объём покупок по часам и цена\n"
                 "красные столбцы — >2× и час закрылся вверх (правило алерта); "
                 "оранжевые — >1,5×")
    ax.xaxis.set_major_locator(mdates.HourLocator(byhour=[0, 6, 12, 18]))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%d %b\n%H:%M UTC"))
    h1, l1 = ax.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, loc="upper left", fontsize=9)
    fig.tight_layout()
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    fig.savefig(args.out, dpi=140)
    print("wrote", args.out)


if __name__ == "__main__":
    main()
