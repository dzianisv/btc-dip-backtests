#!/usr/bin/env python3
"""Print the article TLDR table: one table, uniform metrics per row.

Columns for EVERY row (signals, RSI/MACD filters, entry methods):
  hypothesis (what happens -> what we do -> what we expect)
  confidence: % of cases where the outcome matched the hypothesis
              (entry methods: % of episodes ending positive)
  n: cases / episodes
  median result: median forward return in the row's window
                 (entry methods: median value change, cash counted)
  missed growth: median entry vs lowest close of prior 28 days
                 (entry methods: median avg entry vs episode low
                  + deployed share; MACD cross: share of the
                  low->+72h move already gone, its native unit)

Reuses the exact fire/entry rules of knife.py, interest.py,
funding.py, premium_volume.py, rsi_macd.py, signal_latency.py,
latency.py and allocation.py. Keyless.

Usage: python3 scripts/tldr_table.py
"""
import datetime
import os
import statistics as st
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import binance_daily, bitstamp_daily, weekly_bars
import allocation as A
import funding as F
import premium_volume as PV
import rsi_macd as RM
import signal_latency as SL

CACHE = Path("~/.cache/btc-dip-backtests").expanduser()
TOTAL = 100000


def pc(wins, n):
    return f"{100 * wins / n:.1f}% ({wins}/{n})"


def med_pct(vals):
    return f"{100 * st.median(vals):+.1f}%".replace("-", "−")


def missed(days, entries):
    """Median missed bounce + count, signal_latency definition."""
    m = SL.metrics(days, entries)["missed"]
    return f"+{100 * st.median(m):.1f}%", len(m)


def main():
    CACHE.mkdir(parents=True, exist_ok=True)
    days = binance_daily()
    closes = [d[3] for d in days]
    lows = [d[2] for d in days]
    rows = []  # (group, hypothesis, confidence, n, median, missed)

    # ---- knife / interest (weekly) ----
    def knife_stats(src_days):
        c = [d[3] for d in src_days]
        lo = [d[2] for d in src_days]
        sel = [w for w in weekly_bars(src_days)
               if w["run"] == 1 and w["i"] + 28 < len(src_days)]
        wins = sum(min(lo[w["i"] + 1:w["i"] + 29]) < w["lo"] for w in sel)
        r30 = [c[w["i"] + 30] / w["close"] - 1 for w in sel
               if w["i"] + 30 < len(src_days)]
        return wins, len(sel), r30

    kw_b, kn_b, kr30 = knife_stats(days)
    kw_s, kn_s, _ = knife_stats(bitstamp_daily())
    knife_entries, turn_entries = SL.weekly_entries(days)
    km, kmn = missed(days, knife_entries)
    rows.append(("Сигналы",
        "Неделя закрылась внизу своего диапазона при падении → одной суммой "
        "не покупаем → ждём новый минимум в ближайшие 4 недели",
        f"{pc(kw_b, kn_b)} Binance; {pc(kw_s, kn_s)} Bitstamp",
        f"{kn_b}; {kn_s}",
        f"{med_pct(kr30)} за 30д, если купить на закрытии",
        f"{km} (n={kmn})"))

    interest_entries = SL.interest_entries(days)
    im = SL.metrics(days, interest_entries)
    # confidence both venues via interest.py outcome O1
    import interest as I
    def interest_conf(src_days):
        c = [d[3] for d in src_days]
        lo = [d[2] for d in src_days]
        # reuse signal_latency entry dates only for Binance; for the
        # confidence counts replicate interest.py on each source
        cm, iss = {}, []
        for row in I.coinmetrics():
            date = datetime.date.fromisoformat(row["time"][:10])
            try:
                mvrv = float(row["CapMVRVCur"]); mcap = float(row["CapMrktCurUSD"])
                sply = float(row["SplyCur"]); iss_usd = float(row["IssTotUSD"])
            except (KeyError, TypeError, ValueError):
                continue
            iss.append((date, iss_usd))
            cm[date] = dict(mvrv=mvrv, sply=sply, realized=(mcap / mvrv) / sply)
        iss.sort(); vals = [v for _, v in iss]
        puell = {d: vals[i] / (sum(vals[i - 364:i + 1]) / 365)
                 for i, (d, _) in enumerate(iss) if i >= 364}
        sip = I.bitview_supply_in_profit()
        def asof(t, date):
            for _ in range(10):
                if date in t:
                    return t[date]
                date -= datetime.timedelta(days=1)
        hits, in_run = [], False
        for w in weekly_bars(src_days):
            row, p, s = asof(cm, w["fri"]), asof(puell, w["fri"]), asof(sip, w["fri"])
            checks = []
            if row:
                checks += [row["mvrv"] < 1.0, w["close"] <= 1.10 * row["realized"]]
            if p is not None:
                checks.append(p < 0.5)
            if s is not None and row:
                checks.append(s / row["sply"] < 0.55)
            q = w["loc"] > 0.67 and len(checks) >= 2 and sum(checks) >= 2
            if q and not in_run and w["i"] + 28 < len(src_days):
                hits.append(min(lo[w["i"] + 1:w["i"] + 29]) >= w["lo"]
                            and c[w["i"] + 28] > w["close"])
            in_run = q
        return sum(hits), len(hits)

    iw_b, in_b = interest_conf(days)
    iw_s, in_s = interest_conf(bitstamp_daily())
    rows.append(("Сигналы",
        "Неделя закрылась вверху диапазона и биткоин дешёвый по стоимости "
        "держателей → покупаем → нового минимума не ждём, через 4 недели "
        "цена выше",
        f"{pc(iw_b, in_b)} Binance; {pc(iw_s, in_s)} Bitstamp",
        f"{in_b}; {in_s}",
        f"{med_pct(im['fwd90'])} за 90д (Binance)",
        f"+{100 * st.median(im['missed']):.1f}% (n={len(im['missed'])})"))

    # ---- funding ----
    funding = F.load_funding(CACHE)
    prices = F.PriceSeries(F.load_binance_hourly(CACHE))
    fires = F.find_fires(funding)
    ind = RM.DailyIndicators()

    def funding_rows(ts_list):
        out = []
        for ts in ts_list:
            i = prices.entry_index(ts)
            if i is None:
                continue
            r30 = prices.forward_return(i, 24 * 30)
            if r30 is None:
                continue
            date = datetime.datetime.fromtimestamp(
                prices.ts[i], datetime.timezone.utc).date()
            rsi, hist, _ = ind.at_ts(ts)
            out.append(dict(ts=ts, r30=r30, date=date,
                            entry=prices.close[i], rsi=rsi, hist=hist))
        return out

    cross = funding_rows(fires["capitulation cross"])
    def frow(group, label, sub):
        wins = sum(r["r30"] > 0 for r in sub)
        m, mn = missed(days, [(r["date"], r["entry"]) for r in sub])
        rows.append((group, label, pc(wins, len(sub)), str(len(sub)),
                     f"{med_pct([r['r30'] for r in sub])} за 30д",
                     f"{m} (n={mn})"))
        return wins

    frow("Сигналы",
         "Шорты долго платили лонгам (фандинг отрицательный), потом "
         "перестали → следим, дно близко → цена выше через месяц",
         cross)
    above = funding_rows(fires["above baseline 48h"])
    wins = sum(r["r30"] > 0 for r in above)
    m, mn = missed(days, [(r["date"], r["entry"]) for r in above])
    rows.append(("Сигналы",
        "Толпа в лонгах 48 часов платит extra сверх стандартной ставки "
        "фандинга → не покупаем → покупатели исчерпаны, цена через месяц "
        "не выше",
        f"{pc(len(above) - wins, len(above))} цена не выше "
        f"(выше в {100 * wins / len(above):.1f}%)",
        str(len(above)),
        f"{med_pct([r['r30'] for r in above])} за 30д",
        f"{m} (n={mn}), если бы купили тогда"))

    # ---- premium / volume ----
    start_ts = int(datetime.datetime(2020, 1, 1,
                                     tzinfo=datetime.timezone.utc).timestamp())
    binance = PV.load_binance_hourly(CACHE, start_ts)
    coinbase = PV.load_coinbase_hourly(CACHE, start_ts)
    aligned = [(ts, o, low, close, tb, (coinbase[ts] - close) / close)
               for ts, o, _h, low, close, _v, tb in binance if ts in coinbase]
    pfires = PV.find_fires(aligned)
    b_index = {c[0]: i for i, c in enumerate(binance)}
    b_ts = [c[0] for c in binance]
    b_low = [c[3] for c in binance]
    b_close = [c[4] for c in binance]

    def prow(group, label, indices):
        _f, n, _s, strict_b, _up, _w = PV.score(
            indices, aligned, b_ts, b_index, b_low, b_close)
        wins = round(float(strict_b.rstrip("%")) / 100 * n)
        rets, entries = [], []
        for i in indices:
            ts, entry = aligned[i][0], aligned[i][3]
            k = b_index.get(ts + 72 * 3600)
            if k is not None:
                rets.append(b_close[k] / entry - 1)
            entries.append((datetime.datetime.fromtimestamp(
                ts, datetime.timezone.utc).date(), entry))
        m, mn = missed(days, entries)
        rows.append((group, label, pc(wins, n), str(n),
                     f"{med_pct(rets)} за 72ч", f"{m} (n={mn})"))

    prow("Сигналы",
         "В США 24 часа платят дороже, чем на Binance → американские "
         "деньги пришли, покупаем → разворот за 72 часа без нового минимума",
         pfires["premium >0 24h"])
    prow("Сигналы",
         "Покупок за час в 2 раза больше среднего за сутки и час закрылся "
         "вверх → покупаем → разворот за 72 часа без нового минимума",
         pfires["volume spike 2x"])
    prow("Сигналы",
         "То же объёмное условие 2 часа подряд → покупаем → разворот за "
         "72 часа без нового минимума",
         pfires["volume spike 2x x2h"])

    # ---- RSI / MACD filters ----
    frow("Фильтры RSI и MACD",
         "Фандинг перешёл из минуса в плюс и RSI < 30 → покупаем только "
         "с этим подтверждением → цена выше через месяц",
         [r for r in cross if r["rsi"] is not None and r["rsi"] < 30])
    frow("Фильтры RSI и MACD",
         "Фандинг перешёл из минуса в плюс и RSI < 35 → покупаем только "
         "с этим подтверждением → цена выше через месяц",
         [r for r in cross if r["rsi"] is not None and r["rsi"] < 35])
    macd_sub = [r for r in cross if r["hist"] is not None and r["hist"] > 0]
    wins = sum(r["r30"] > 0 for r in macd_sub)
    m, mn = missed(days, [(r["date"], r["entry"]) for r in macd_sub])
    split_ts = int(datetime.datetime(2023, 1, 1,
                                     tzinfo=datetime.timezone.utc).timestamp())
    post = [r for r in macd_sub if r["ts"] >= split_ts]
    post_wins = sum(r["r30"] > 0 for r in post)
    rows.append(("Фильтры RSI и MACD",
        "Фандинг перешёл из минуса в плюс и MACD выше сигнальной линии → "
        "покупаем только с этим подтверждением → цена выше через месяц",
        f"{pc(wins, len(macd_sub))}; после 2023 {pc(post_wins, len(post))}",
        f"{len(macd_sub)}; {len(post)}",
        f"{med_pct([r['r30'] for r in macd_sub])} за 30д",
        f"{m} (n={mn})"))

    def prem_rsi(pred):
        out = []
        for i in pfires["premium >0 24h"]:
            rsi, _h, _p = ind.at_ts(aligned[i][0])
            if rsi is not None and pred(rsi):
                out.append(i)
        return out

    prow("Фильтры RSI и MACD",
         "В США 24 часа платят дороже, чем на Binance, и RSI < 30 → "
         "покупаем → разворот за 72 часа без нового минимума",
         prem_rsi(lambda r: r < 30))
    prow("Фильтры RSI и MACD",
         "В США 24 часа платят дороже, чем на Binance, и RSI > 50 → "
         "покупаем → разворот за 72 часа без нового минимума",
         prem_rsi(lambda r: r > 50))

    rsi_idx = [i for i in range(1, len(ind.closes) - 30)
               if ind.rsi[i] is not None and ind.rsi[i - 1] is not None
               and ind.rsi[i] < 30 <= ind.rsi[i - 1]]
    rsi_rets = [ind.closes[i + 30] / ind.closes[i] - 1 for i in rsi_idx]
    m, mn = missed(days, [(ind.dates[i], ind.closes[i]) for i in rsi_idx])
    rows.append(("Фильтры RSI и MACD",
        "RSI(14) первый день ниже 30 → покупаем по перепроданности → "
        "цена выше через месяц",
        pc(sum(r > 0 for r in rsi_rets), len(rsi_rets)),
        str(len(rsi_rets)),
        f"{med_pct(rsi_rets)} за 30д",
        f"{m} (n={mn})"))

    # MACD cross latency + forward outcome (rsi_macd.py definition)
    import bisect
    candles = F.load_binance_hourly(CACHE)
    hc = [c[4] for c in candles]; hl = [c[3] for c in candles]
    hts = [c[0] for c in candles]
    hist = RM.macd_hist_series(hc)
    shares, fwd72 = [], []
    for i in range(28 * 24, len(candles) - 72):
        if hist[i] is None or hist[i - 1] is None:
            continue
        if not (hist[i - 1] <= 0 < hist[i]) or hts[i] - hts[i - 1] != 3600:
            continue
        if hc[i] > 0.90 * max(hc[i - 28 * 24:i + 1]):
            continue
        low72 = min(hl[i - 71:i + 1])
        j = bisect.bisect_left(hts, hts[i] + 72 * 3600)
        if j >= len(hts) or hts[j] != hts[i] + 72 * 3600:
            continue
        if hc[j] - low72 <= 0:
            continue
        shares.append((hc[i] - low72) / (hc[j] - low72))
        fwd72.append(hc[j] / hc[i] - 1)
    rows.append(("Фильтры RSI и MACD",
        "MACD пересёк сигнальную линию вверх в падении → покупаем по "
        "пересечению → цена выше через 72 часа",
        pc(sum(r > 0 for r in fwd72), len(fwd72)),
        str(len(fwd72)),
        f"{med_pct(fwd72)} за 72ч",
        f"{100 * st.median(shares):.0f}% движения от минимума уже прошло"))

    # ---- entry methods are hypotheses too ----
    def entry_row(label, anchor, fn):
        eps = A.episodes(days, anchor)
        vals, deps, above_low = [], [], []
        for i0 in eps:
            btc, spent = fn(i0)
            vals.append((btc * closes[i0 + 180] + TOTAL - spent) / TOTAL - 1)
            deps.append(spent / TOTAL)
            ep_low = min(lows[i0:i0 + 180])
            above_low.append((spent / btc) / ep_low - 1 if btc else 0.0)
        rows.append(("Способы входа", label,
                     pc(sum(v > 0 for v in vals), len(vals)),
                     str(len(vals)),
                     f"{med_pct(vals)} за 180д",
                     f"средняя цена входа +{100 * st.median(above_low):.1f}% "
                     f"к минимуму эпизода; вложено "
                     f"{100 * st.median(deps):.0f}% суммы"))

    # wait for uptrend: latency.py episodes
    wk = weekly_bars(days)
    episodes, cur = [], None
    for w in wk:
        if w["run"] >= 1 and cur is None:
            cur = dict(start=w)
        elif cur is not None and (not w["gate"] or w["loc"] > 0.67):
            cur["end"] = w
            episodes.append(cur)
            cur = None
    wait_rets, wait_above = [], []
    for e in episodes:
        if e["end"]["loc"] <= 0.67:
            continue
        i0, end_i = e["start"]["i"], e["end"]["i"]
        horizon = min(end_i + 90, len(closes) - 1)
        pt = e["end"]["close"]
        wait_rets.append(closes[horizon] / pt - 1)
        wait_above.append(pt / min(lows[i0:end_i + 1]) - 1)
    rows.append(("Способы входа",
        "Ждём, пока неделя закроется в верхней трети после ножа, и "
        "покупаем тогда → входим после подтверждения разворота → "
        "эпизод заканчивается в плюсе",
        pc(sum(r > 0 for r in wait_rets), len(wait_rets)),
        str(len(wait_rets)),
        f"{med_pct(wait_rets)} к концу эпизода +90д",
        f"вход +{100 * st.median(wait_above):.1f}% к минимуму эпизода; "
        f"вложено 100% суммы"))

    entry_row("Ставим лестницу лимитов с шагом −12.5% × 5 при старте на "
              "−38% от годового пика → покупаем частями на уровнях ниже → "
              "через 180 дней в плюсе",
              0.62, lambda i0: A.ladder(days, i0, 0.125, 5, 1.0, TOTAL))
    entry_row("Ставим лестницу по уровням стоимости STH / realized / LTH "
              "при старте на −38% → покупаем частями на этих уровнях → "
              "через 180 дней в плюсе",
              0.62, lambda i0: A.cost_basis_ladder(days, i0, TOTAL))
    entry_row("DCA 5 недель при старте на −30% от годового пика → "
              "покупаем равными частями каждую неделю → через 180 дней "
              "в плюсе",
              0.70, lambda i0: A.dca(days, i0, 5, TOTAL))
    entry_row("DCA 5 недель при старте на −50% от годового пика → "
              "покупаем равными частями каждую неделю → через 180 дней "
              "в плюсе",
              0.50, lambda i0: A.dca(days, i0, 5, TOTAL))
    entry_row("Всё сразу при старте на −38% от годового пика → покупаем "
              "одной суммой → через 180 дней в плюсе",
              0.62, lambda i0: (TOTAL / closes[i0], TOTAL))
    entry_row("Всё сразу при старте на −50% от годового пика → покупаем "
              "одной суммой → через 180 дней в плюсе",
              0.50, lambda i0: (TOTAL / closes[i0], TOTAL))

    print("| Гипотеза: что происходит → что делаем → чего ждём | "
          "Confidence, % случаев исход как ожидалось | n | "
          "Медианный результат | Пропущенный рост |")
    print("|---|---:|---:|---:|---|")
    group = None
    for g, hyp, conf, n, med, miss in rows:
        if g != group:
            print(f"| **{g}** |  |  |  |  |")
            group = g
        print(f"| {hyp} | {conf} | {n} | {med} | {miss} |")


if __name__ == "__main__":
    main()
