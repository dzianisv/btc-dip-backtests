#!/usr/bin/env python3
"""Hourly knife: can hourly candles call the knife instantly?

The weekly knife (week closes in the bottom third of its range inside a
drawdown gate) predicts a new low within 28d in 87.4% (76/87, Binance).
But it is only known on Friday. Question: does an hourly candle closing
in the bottom third of its range, inside the same gate, predict a new
low just as well -- instantly, any hour of any day?

Gate: same knife gate as knife.py (close <= -10% from trailing 364d max
close OR close below a falling 210d MA), computed on daily bars
(common.gate_flags). An hour uses the gate of the prior completed UTC
day, so no lookahead from the current day's close.

Rules (signal hour i, entry at close[i], all inside the gate):
  loc33          hourly loc = (close-low)/(high-low) < 0.33
  streak2/3/6    2 / 3 / 6 consecutive loc33 hours (fire at completion,
                 once per run; hours must be consecutive in time)
  loc20          hourly loc < 0.2
  loc33_below24  loc33 and close below the low of the prior 24 hours
  base_gate      any gate hour (base rate for comparison)

Dedup: first fire per 28d window per rule (episodes); raw fire count
printed alongside. Outcome: new low below the signal hour's low within
28d (also 72h and 7d rates), median +30d return, median adverse (min
low of next 28d vs entry close), missed growth (entry close vs min
close of prior 28d). Main rule split pre-2023 / 2023+.

Caveat built into the printout: an hour's low is a trivial hurdle (the
weekly knife must break a whole week's low), so two harder references
are printed too -- new low below the prior 7d / prior 28d low within
28d, the hourly analogue of breaking the episode low. The base_gate
row shows how often any of this happens with no signal at all.

Data: Binance BTCUSDT hourly klines 2017-2026, keyless
(data-api.binance.vision), cached in ~/.cache/btc-dip-backtests/
(shared binance_btcusdt_1h.csv with premium_volume.py / funding.py).

Usage: python3 scripts/hourly_knife.py
"""
import datetime
import os
import statistics as st
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import CACHE, binance_daily, gate_flags
from premium_volume import load_binance_hourly

START_TS = 1501545600  # 2017-08-01 UTC, first Binance BTCUSDT day
H28 = 28 * 24          # 28 days in hours (dedup + outcome window)


def load_hours():
    """[(ts, open, high, low, close), ...] completed hours only."""
    rows = load_binance_hourly(Path(CACHE), START_TS)
    return [(r[0], r[1], r[2], r[3], r[4]) for r in rows]


def gate_by_hour(hours):
    """Gate flag per hour from the prior completed UTC day's daily bar."""
    days = binance_daily()
    today = datetime.datetime.now(datetime.timezone.utc).date()
    if days and days[-1][0] >= today:  # drop incomplete final day
        days = days[:-1]
    gate = gate_flags(days)
    by_date = {d[0]: g for d, g in zip(days, gate)}
    out = []
    for ts, *_ in hours:
        date = datetime.datetime.fromtimestamp(
            ts, datetime.timezone.utc).date()
        out.append(by_date.get(date - datetime.timedelta(days=1), False))
    return out


def rules(hours, gate):
    ts = [h[0] for h in hours]
    hi = [h[2] for h in hours]
    lo = [h[3] for h in hours]
    c = [h[4] for h in hours]
    loc = [(c[i] - lo[i]) / (hi[i] - lo[i]) if hi[i] > lo[i] else 0.5
           for i in range(len(hours))]
    knife = [gate[i] and loc[i] < 0.33 for i in range(len(hours))]

    out = {k: [] for k in ["loc33", "streak2", "streak3", "streak6",
                           "loc20", "loc33_below24", "base_gate"]}
    run = 0
    for i in range(len(hours)):
        if i and ts[i] - ts[i - 1] != 3600:  # outage gap breaks streaks
            run = 0
        run = run + 1 if knife[i] else 0
        if gate[i]:
            out["base_gate"].append(i)
        if knife[i]:
            out["loc33"].append(i)
            if run in (2, 3, 6):
                out[f"streak{run}"].append(i)
            if (i >= 24 and ts[i] - ts[i - 24] == 24 * 3600
                    and c[i] < min(lo[i - 24:i])):
                out["loc33_below24"].append(i)
        if gate[i] and loc[i] < 0.2:
            out["loc20"].append(i)
    return out


def evaluate(hours, fires):
    """Dedup 28d, then outcome stats. Fires need +30d of data to score."""
    lo = [h[3] for h in hours]
    c = [h[4] for h in hours]
    raw = [i for i in fires if i + 30 * 24 < len(hours) and i >= H28]
    sig, last = [], -10 ** 9
    for i in raw:
        if i - last > H28:
            sig.append(i)
            last = i

    def stats(idxs):
        if not idxs:
            return None

        def rate(hours_fwd):
            wins = sum(1 for i in idxs
                       if min(lo[i + 1:i + 1 + hours_fwd]) < lo[i])
            return wins, wins / len(idxs)

        w72, r72 = rate(72)
        w7, r7 = rate(7 * 24)
        w28, r28 = rate(H28)

        def below_prior(lookback):
            wins = sum(1 for i in idxs
                       if min(lo[i + 1:i + 1 + H28])
                       < min(lo[i - lookback + 1:i + 1]))
            return wins, wins / len(idxs)

        wp7, rp7 = below_prior(7 * 24)
        wp28, rp28 = below_prior(H28)
        return dict(
            n=len(idxs), wins=w28, conf=r28,
            w72=w72, r72=r72, w7=w7, r7=r7,
            wp7=wp7, rp7=rp7, wp28=wp28, rp28=rp28,
            med30=st.median(c[i + 30 * 24] / c[i] - 1 for i in idxs),
            adverse=st.median(min(lo[i + 1:i + 1 + H28]) / c[i] - 1
                              for i in idxs),
            missed=st.median(c[i] / min(c[i - H28 + 1:i + 1]) - 1
                             for i in idxs))

    split = int(datetime.datetime(2023, 1, 1,
                                  tzinfo=datetime.timezone.utc).timestamp())
    pre = [i for i in sig if hours[i][0] < split]
    post = [i for i in sig if hours[i][0] >= split]
    return dict(raw=len(raw), all=stats(sig), pre=stats(pre),
                post=stats(post),
                dates=[datetime.datetime.fromtimestamp(
                    hours[i][0], datetime.timezone.utc) for i in sig])


def fmt(s):
    if not s:
        return "n=0"
    return (f"{s['conf']:.1%} ({s['wins']}/{s['n']}) | "
            f"{s['r72']:.1%} | {s['r7']:.1%} | "
            f"{s['rp7']:.1%} ({s['wp7']}/{s['n']}) | "
            f"{s['rp28']:.1%} ({s['wp28']}/{s['n']}) | {s['n']} | "
            f"{s['med30']:+.1%} | {s['adverse']:+.1%} | {s['missed']:+.1%}")


def main():
    hours = load_hours()
    gate = gate_by_hour(hours)
    first = datetime.datetime.fromtimestamp(hours[0][0],
                                            datetime.timezone.utc)
    last = datetime.datetime.fromtimestamp(hours[-1][0],
                                           datetime.timezone.utc)
    print(f"Binance BTCUSDT hourly {first:%Y-%m-%d}..{last:%Y-%m-%d %H}:00 UTC, "
          f"{len(hours)} hours, gate hours {sum(gate)} "
          f"({sum(gate) / len(hours):.1%})")
    print("gate = prior completed day: dd<=-10% from 364d max close OR "
          "below falling 210d MA")
    print()
    print("| rule | new low < hour low, 28d | 72h | 7d | "
          "< prior-7d low, 28d | < prior-28d low, 28d | n episodes | "
          "med +30d | med adverse 28d | missed | raw fires |")
    print("|---|---|---|---|---|---|---:|---|---|---|---:|")
    results = {}
    for name, fires in rules(hours, gate).items():
        ev = evaluate(hours, fires)
        results[name] = ev
        print(f"| {name} | {fmt(ev['all'])} | {ev['raw']} |")
    print()
    for name in ["loc33", "streak3", "loc33_below24", "base_gate"]:
        ev = results[name]
        print(f"{name} split: pre-2023 {fmt(ev['pre'])} ; "
              f"2023+ {fmt(ev['post'])}")
    print()
    print("comparator weekly knife (knife.py): new low 28d 87.4% (76/87) "
          "Binance, med +30d +1.9%, missed +4.2% (n=85)")


if __name__ == "__main__":
    main()
