# btc-dip-backtests

Backtests for buying a falling Bitcoin: which signals work, which don't,
and how to deploy cash into a dip. Companion repo to the article
«Как покупать падающий биткоин» (Substack draft, Dec 2026).

Every script is stdlib-only Python 3, keyless, and downloads its own data
(cached in `~/.cache/btc-dip-backtests/`). No API keys anywhere.
`scripts/flow_trend.py` (round 29) and `scripts/cvdd_bottom.py` (round 30) also need numpy
and pandas, and cache under `~/.cache/btc-flow-trend/` and `~/.cache/btc-cvdd/` so they do not
collide with `binance_daily.json`.

## TLDR

### Что проверяли

30 раундов гипотез: положение закрытия внутри недельного, дневного и часового диапазона; «интерес вернулся» — неделя в верхней трети плюс дешёвая зона; фандинг — капитуляция шортов и толпа в лонгах; премия Coinbase; всплеск объёма, его длительность и суммарный объём; фильтры RSI и MACD; комбинации сигналов и брутфорс 4 060 пар и троек признаков; комбинации с долгосрочными держателями; индекс страха и жадности; объём и доля Coinbase, сброс открытого интереса, ликвидации лонгов, DVOL, рост предложения стейблкоинов, оттоки с бирж и активные адреса; уровни realized price, LTH, STH и value zone; способы входа — лестница, DCA, одна сумма и ожидание подтверждения; денежные потоки ETF, бирж и стейблкоинов как признак смены тренда.

### Что сработало

| Что сработало | Цифры | Роль |
|---|---|---|
| Неделя закрылась в нижней трети диапазона при падении → новый минимум за 28 дней | 87.4%, n=87 | Запрет одной суммы |
| День закрылся в нижней трети → новый минимум за 28 дней | 91.9% при базе 88.2% | Раннее предупреждение, ждать пятницу |
| Фандинг долго был отрицательным и перешёл в плюс → цена выше через 30 дней | 72.5%, n=109; новый минимум сначала в 97.2% | Внимание: дно близко, не вход |
| Неделя в верхней трети и биткоин дешёвый по стоимости держателей → нет нового минимума, через 4 недели цена выше | 72.7% Binance, n=11; 60.9% Bitstamp, n=23; пропущено +10.4% | Подтверждение входа, выборка маленькая |
| Суммарный объём покупок за 17 часов вдвое выше ожидаемого → нет нового минимума за 72 часа и цена выше | 65.2%, n=66 | Кандидат, ещё не live |
| Способ входа зависит от глубины падения | Лестница на −30…−45%; DCA или одна сумма на −50% и глубже | Способ входа |

Надёжно работает только сигнал падения. Сигнала входа с хорошей уверенностью нет: фандинг предупреждает рано, «интерес вернулся» подтверждает поздно и на маленькой выборке, суммарный объём пока только кандидат.

### Что не сработало

Премия Coinbase около 48%; один час объёма больше 2× — 42.7%; день в верхней трети — 40.4%; RSI и MACD как фильтры не улучшают сигналы; комбинации не дают выше 60% при n≥20; брутфорс 4 060 комбинаций не нашёл хорошего набора; комбинации с LTH — 0 из 54; индекс страха и жадности: лучший порог ниже 15 даёт нет нового минимума за 28 дней и цену выше через месяц только в 39.1% случаев (9/23), хуже базы падения 40.5%. Новые идеи раунда 28 — объём и доля Coinbase, сброс открытого интереса, ликвидации, DVOL, рост стейблкоинов, оттоки с бирж — ни одна не даёт 60% при n≥20; лучшие ячейки 61.5% при n=13 каждая (рост стейблкоинов за 30 дней больше 2% и дневной объём Coinbase больше 3×). Раунд 29 — те же потоки (нетто ETF, нетто бирж, рост USDT+USDC) как признак смены тренда, а не покупки в падении: ни одно правило не обходит базу при достаточном n; лучший кандидат — 4-недельный рост стейблкоинов впервые становится положительным, верное направление за 4 недели в 77% случаев против базы 54% (n=13).

## Полная таблица гипотез: аудит Раунд 30 — CVDD (линия «дна» Willy Woo): цена закрылась ниже неё впервые 2026-12-04; прошлые дна (2015, 2018, 2022) подошли к ней на 4–14%, и после захода в зону 1.1–1.3×CVDD рост был через 12/26/52 недели, но событий всего 2–6 (максимум 11 у перцентильных правил), так что планка 75% при n≥20 не достижима и не пройдена.

Одна таблица, у каждой строки одни и те же метрики. Confidence — % случаев, где исход совпал с гипотезой; для способов входа гипотеза — «через 180 дней в плюсе», confidence — доля эпизодов, закончившихся в плюсе (стоимость с учётом невложенного кэша, $100 000). n — число случаев или эпизодов. Медианный результат — медиана изменения цены в окне строки; для способов входа — медиана изменения стоимости. Пропущенный рост — медиана входа относительно минимума закрытия за 28 дней до сигнала (Binance, дневные закрытия): сколько отскока уже случилось, пока сигнал подтверждался; для способов входа — средняя цена входа относительно минимума эпизода и вложенная доля суммы. Таблица печатается скриптами `scripts/tldr_table.py` (сигналы, фильтры, способы входа) и `scripts/combos.py` (строки комбинаций) и `scripts/volume_duration.py` (строка суммарного объёма).

| Гипотеза: что происходит → что делаем → чего ждём | Confidence, % случаев исход как ожидалось | n | Медианный результат | Пропущенный рост |
|---|---:|---:|---:|---|
| **Сигналы** |  |  |  |  |
| Неделя закрылась внизу своего диапазона при падении → одной суммой не покупаем → ждём новый минимум в ближайшие 4 недели | 87.4% (76/87) Binance; 83.9% (94/112) Bitstamp | 87; 112 | +1.9% за 30д, если купить на закрытии | +4.2% (n=85) |
| Неделя закрылась вверху диапазона и биткоин дешёвый по стоимости держателей → покупаем → нового минимума не ждём, через 4 недели цена выше | 72.7% (8/11) Binance; 60.9% (14/23) Bitstamp | 11; 23 | +44.9% за 90д (Binance) | +10.4% (n=11) |
| Шорты долго платили лонгам (фандинг отрицательный), потом перестали → следим, дно близко → цена выше через месяц | 72.5% (79/109) | 109 | +4.5% за 30д | +8.1% (n=108) |
| Толпа в лонгах 48 часов платит extra сверх стандартной ставки фандинга → не покупаем → покупатели исчерпаны, цена через месяц не выше | 62.5% (25/40) цена не выше (выше в 37.5%) | 40 | −3.3% за 30д | +22.5% (n=40), если бы купили тогда |
| В США 24 часа платят дороже, чем на Binance → американские деньги пришли, покупаем → разворот за 72 часа без нового минимума | 46.0% (133/289) | 289 | +0.5% за 72ч | +11.9% (n=289) |
| Покупок за час в 2 раза больше среднего за сутки и час закрылся вверх → покупаем → разворот за 72 часа без нового минимума | 42.7% (994/2328) | 2328 | +0.3% за 72ч | +9.4% (n=2247) |
| То же объёмное условие 2 часа подряд → покупаем → разворот за 72 часа без нового минимума | 47.8% (221/462) | 462 | +0.4% за 72ч | +10.8% (n=447) |
| Покупок суммарно за 17 часов вдвое больше среднего темпа предыдущих суток, в падении → покупаем → разворот за 72 часа без нового минимума | 65.2% (43/66); после 2023 75.9% (22/29); нет нового минимума за 28 дней и цена выше через месяц только 48.5% (32/66) | 66 | +2.1% за 72ч | +6.2% (n=66) |
| Индекс страха и жадности впервые ниже 15 при падении → покупаем по экстремальному страху → нет нового минимума за 28 дней и цена выше через месяц | 39.1% (9/23); цена выше через месяц 65.2%, но медиана +90д −9.2% | 23 | +2.4% за 30д | +0.8% (n=23) |
| Предложение стейблкоинов выросло больше чем на 2% за 30 дней при падении → покупаем по притоку ликвидности → нет нового минимума за 28 дней и цена выше через месяц | 61.5% (8/13); после 2023 66.7% (4/6) | 13 | +7.0% за 30д | +7.8% (n=13) |
| Дневной объём Coinbase больше 3× среднего за 30 дней и день закрылся вверх при падении → покупаем по американскому объёму → нет нового минимума за 28 дней и цена выше через месяц | 61.5% (8/13); после 2023 66.7% (2/3) | 13 | +12.8% за 30д | +12.2% (n=13) |
| **Фильтры RSI и MACD** |  |  |  |  |
| Фандинг перешёл из минуса в плюс и RSI < 30 → покупаем только с этим подтверждением → цена выше через месяц | 62.5% (5/8) | 8 | +1.1% за 30д | +1.9% (n=8) |
| Фандинг перешёл из минуса в плюс и RSI < 35 → покупаем только с этим подтверждением → цена выше через месяц | 66.7% (10/15) | 15 | +2.7% за 30д | +3.5% (n=15) |
| Фандинг перешёл из минуса в плюс и MACD выше сигнальной линии → покупаем только с этим подтверждением → цена выше через месяц | 81.0% (47/58); после 2023 70.6% (24/34) | 58; 34 | +9.7% за 30д | +11.4% (n=58) |
| В США 24 часа платят дороже, чем на Binance, и RSI < 30 → покупаем → разворот за 72 часа без нового минимума | 50.0% (4/8) | 8 | +1.3% за 72ч | +4.6% (n=8) |
| В США 24 часа платят дороже, чем на Binance, и RSI > 50 → покупаем → разворот за 72 часа без нового минимума | 45.9% (79/172) | 172 | +0.0% за 72ч | +19.0% (n=172) |
| RSI(14) первый день ниже 30 → покупаем по перепроданности → цена выше через месяц | 51.4% (18/35) | 35 | +0.4% за 30д | +0.0% (n=35) |
| MACD пересёк сигнальную линию вверх в падении → покупаем по пересечению → цена выше через 72 часа | 65.7% (646/983) | 983 | +1.4% за 72ч | 71% движения от минимума уже прошло |
| Покупок за час вдвое больше среднего и RSI > 50 → покупаем → нет нового минимума за 28 дней и цена выше через месяц | 50.0% (33/66) | 66 | +1.6% за 30д | +14.3% (n=66) |
| Покупок за час вдвое больше среднего и RSI < 35 → покупаем → нет нового минимума за 28 дней и цена выше через месяц | 24.2% (8/33) | 33 | +1.9% за 30д | +0.2% (n=33) |
| Покупок за час вдвое больше среднего и день закрылся в верхней трети → покупаем на закрытии дня → нет нового минимума за 28 дней и цена выше через месяц | 39.3% (35/89) | 89 | +0.7% за 30д | +8.7% (n=89) |
| День закрылся в верхней трети и RSI > 50 → покупаем → нет нового минимума за 28 дней и цена выше через месяц | 53.3% (32/60) | 60 | +3.0% за 30д | +14.2% (n=60) |
| День закрылся в верхней трети и RSI < 35 → покупаем → нет нового минимума за 28 дней и цена выше через месяц | 13.6% (3/22) | 22 | −0.5% за 30д | +0.6% (n=22) |
| Всплеск объёма и пересечение фандинга в пределах 48 часов → покупаем → нет нового минимума за 28 дней и цена выше через месяц | 50.0% (15/30) | 30 | +2.5% за 30д | +7.0% (n=30) |
| Всплеск объёма и долгосрочные держатели продают в убыток (LTH SOPR < 1) → покупаем → нет нового минимума за 28 дней и цена выше через месяц | 51.3% (20/39); после 2023 53.8% (7/13) | 39 | +4.3% за 30д | +5.2% (n=39) |
| RSI > 50, всплеск объёма и стоимость краткосрочных держателей выше долгосрочных → покупаем → нет нового минимума за 28 дней и цена выше через месяц | 58.3% (21/36) Binance; 60.0% (21/35) Bitstamp | 36; 35 | +6.0% за 30д | +17.6% (n=36) |
| Цена впервые ушла ниже стоимости долгосрочных держателей → покупаем по капитуляции → нет нового минимума за 28 дней и цена выше через месяц | 20.0% (1/5) Binance; 16.7% (1/6) Bitstamp | 5; 6 | −7.1% за 30д | +0.0% (n=5) |
| **Способы входа** |  |  |  |  |
| Ждём, пока неделя закроется в верхней трети после ножа, и покупаем тогда → входим после подтверждения разворота → эпизод заканчивается в плюсе | 47.9% (35/73) | 73 | −2.9% к концу эпизода +90д | вход +12.0% к минимуму эпизода; вложено 100% суммы |
| Ставим лестницу лимитов с шагом −12.5% × 5 при старте на −38% от годового пика → покупаем частями на уровнях ниже → через 180 дней в плюсе | 50.0% (5/10) | 10 | +3.8% за 180д | средняя цена входа +20.2% к минимуму эпизода; вложено 60% суммы |
| Ставим лестницу по уровням стоимости STH / realized / LTH при старте на −38% → покупаем частями на этих уровнях → через 180 дней в плюсе | 50.0% (5/10) | 10 | +6.3% за 180д | средняя цена входа +34.6% к минимуму эпизода; вложено 100% суммы |
| DCA 5 недель при старте на −30% от годового пика → покупаем равными частями каждую неделю → через 180 дней в плюсе | 41.7% (5/12) | 12 | −9.3% за 180д | средняя цена входа +37.9% к минимуму эпизода; вложено 100% суммы |
| DCA 5 недель при старте на −50% от годового пика → покупаем равными частями каждую неделю → через 180 дней в плюсе | 50.0% (4/8) | 8 | +19.1% за 180д | средняя цена входа +38.7% к минимуму эпизода; вложено 100% суммы |
| Всё сразу при старте на −38% от годового пика → покупаем одной суммой → через 180 дней в плюсе | 40.0% (4/10) | 10 | −17.3% за 180д | средняя цена входа +36.4% к минимуму эпизода; вложено 100% суммы |
| Всё сразу при старте на −50% от годового пика → покупаем одной суммой → через 180 дней в плюсе | 50.0% (4/8) | 8 | +18.8% за 180д | средняя цена входа +31.0% к минимуму эпизода; вложено 100% суммы |

Правило по глубине: на −30…−45% выигрывает лестница, на −50% и глубже — быстрое вложение, лестница отстаёт из-за лежащего кэша.

## Уровни оценки и сигналы входа — это разное

| Тип | Что показывает | Чего не показывает | Пример |
|---|---|---|---|
| **A. Логичные уровни / контекст оценки** | Где цена относительно стоимости держателей и прошлого пика: дёшево или дорого | Когда будет разворот. Цена может месяцами оставаться ниже такого уровня | Realized price, LTH, STH, value zone, глубина падения от пика. Эпизоды ниже LTH длились 133–294 дня |
| **B. Сигналы входа / тайминг** | Когда поток покупок или закрытия изменились; у каждого сигнала есть confidence, n и пропущенный рост | Что цена уже дёшево относительно стоимости держателей | Knife warning — не покупать; interest returned; funding capitulation; premium streak; volume spike; daily top-third |
| **C. Способы входа** | Как заводить деньги частями или одной суммой | Ни где дно, ни когда разворот | DCA, лестница лимитов, покупка одной суммой |

Уровень — не сигнал входа, а сигнал — не уровень. «Interest returned» соединяет оба типа: недельное закрытие в верхней трети — сигнал тайминга, value zone — контекст оценки. Строка про первый уход ниже LTH в TLDR — проверка уровня как сигнала; она провалилась: confidence 20.0% (1/5).

## Сколько роста пропускает сигнал

Недельное закрытие и пересечение фандинга — медленные сигналы: они подтверждаются после того, как часть отскока уже прошла. Измерено одинаково для всех сигналов на Binance spot, дневные закрытия UTC, вход по цене сигнала. Пропущенный рост: вход относительно минимума закрытия за 28 дней до сигнала. Просадка после: минимум закрытия за следующие 28 дней относительно входа. Доля движения: какая часть пути от минимума до максимума закрытия следующих 90 дней уже пройдена к входу. Срабатывание засчитано, только если есть +90 дней данных, поэтому n меньше, чем в таблицах confidence.

![Пропущенный рост и просадка после входа по сигналам](https://raw.githubusercontent.com/dzianisv/btc-dip-backtests/main/charts/signal_latency.png)

| Сигнал входа | n | Пропущенный рост, медиана (p25–p75) | Просадка после, медиана | Доля движения пропущена | +30д | +90д |
|---|---|---|---|---|---|---|
| Купить в пятницу на закрытии недели ножа (для контраста) | 85 | +4.2% (+0.4…+10.1%) | −6.8% | 13% | +1.9% | −1.5% |
| Купить, когда фандинг перешёл из минуса в плюс | 108 | +8.1% (+4.7…+13.4%) | −4.3% | 20% | +4.5% | +17.9% |
| Купить после 24 часов премии Coinbase | 289 | +11.9% (+5.7…+23.0%) | −6.0% | 33% | +2.4% | +8.7% |
| Купить после недели в верхней трети | 72 | +10.3% (+6.9…+14.8%) | −6.1% | 35% | +0.1% | −1.6% |
| Купить по сигналу «интерес вернулся» (неделя вверху + дёшево по стоимости держателей) | 11 | +10.4% (+7.6…+13.8%) | −6.2% | 12% | +6.3% | +44.9% |

Читать так. Самый ранний из сигналов разворота — пересечение фандинга: пропускает +8.1% отскока и оставляет наименьшую просадку после входа, −4.3% по дневным закрытиям (−6.6% по часовым минимумам, см. раздел про фандинг). Недельное закрытие в верхней трети медленнее: +10.3% уже пропущено, треть всего движения, а медиана следующих 30–90 дней около нуля. Фильтр зоны ценности цену входа не улучшает, те же +10.4%, он отбирает эпизоды, где дальше было куда расти, но n=11. Премия Coinbase пропускает больше всех, +11.9%: 24 часа положительной премии означают, что рост уже идёт сутки. Покупка прямо в нож пропускает меньше всех, +4.2%, и платит за это самой глубокой просадкой после, −6.8% в медиане и новый минимум в 87% случаев.

## Results in one table

| Test | Result | n |
|---|---|---|
| Knife week (loc<0.33 in a drawdown gate) → new low in 28d | **83.9%** Bitstamp 2014–2026, **87.4%** Binance 2017–2026 | 112 / 87 |
| Control loc>0.67, same gate → new low in 28d | 38.1% / 38.9% | 147 / 113 |
| Interest returned (loc>0.67 + value zone ≥2/4) → no new low 4w, higher close | 60.9% Bitstamp, 72.7% Binance | 23 / 11 |
| Turn signal latency: bounce already missed | median +10.2% | 73 |
| Funding capitulation cross → price higher in 30d | 72.5%, median +4.50% | 109 |
| Funding above baseline, 48h streak → higher in 30d | 37.5% (base rate 55.2%) | 40 |
| Coinbase premium >0 for 24h → strict reversal B 72h (no new 72h low, close up) | 46.0% | 289 |
| Volume spike 2×, 2 consecutive hours → strict reversal B 72h | 47.8% | 462 |
| Funding cross + RSI<30 / + MACD hist>0 → higher in 30d | 62.5% / 81.0% (holdout 70.6%) vs 72.5% unfiltered | 8 / 58 |
| Cost-basis ladder STH/realized/LTH, value at +180d (median) | **+6.3%** ($106,285 of $100k, 100% deployed) | 10 episodes |
| Ladder step −12.5% ×5, value at +180d (median, incl. cash) | **+3.8%** ($103,781, $60k deployed) | 10 episodes |
| DCA 10 weeks, same | −13.2% | 10 episodes |
| Lump sum at episode start, same | −17.3% | 10 episodes |

Allocation rows above start at −38% from the 364-day peak. The winner
depends on entry depth (`scripts/depth_sweep.py`, median at +180d,
cash counted):

| Start | n | Lump | DCA 5w | Ladder −12.5% ×5 | STH/realized/LTH |
|---|---|---|---|---|---|
| −20% | 16 | +5.3% | +6.4% | +6.2% | +2.7% |
| −25% | 15 | +0.4% | −3.7% | +4.5% | +6.2% |
| −30% | 12 | −13.8% | −9.3% | −0.6% | −0.1% |
| −35% | 10 | −17.7% | −15.0% | −4.0% | −1.2% |
| −38% | 10 | −17.3% | −13.0% | +3.8% | +6.3% |
| −40% | 10 | −10.9% | −8.9% | +9.7% | +8.3% |
| −45% | 9 | +1.9% | −4.1% | +9.2% | +0.6% |
| −50% | 8 | +18.8% | +19.1% | +6.2% | +7.4% |
| −55% | 6 | +15.9% | +21.0% | +19.9% | +19.4% |
| −60% | 6 | +27.9% | +18.7% | +7.1% | +27.5% |
| −65% | 4 | −12.6% | −19.3% | +0.1% | −3.0% |
| −70% | 2 | +18.0% | +45.0% | +45.6% | +28.7% |
| −75% | 2 | +76.3% | +89.1% | +39.0% | +77.3% |
| −80% | 1 | +115.3% | +119.5% | +52.3% | +115.3% |

At −20..−25% the methods tie. At −30..−45% ladder / cost-basis
levels lead, lump and DCA are underwater. At −50% and deeper lump
and DCA 5w take over and the ladder lags, because its edge was
unspent cash and deep down the cash just sits idle. Rule: ladder
early, fast deployment deep. Deeper still: at −65% the median is
still negative (bear markets continued, n=4); at −70..−80% gains
are huge but n=1–2 (2018 and 2022 bottoms), and the ladder lags
badly there (+52% vs +120% at −80%) because cash sits idle.
Deep-end cells are n=1–8.

![Median +180d by entry depth](charts/depth_vs_method.png)

![Net worth, start at −50% from peak](charts/networth_history_minus50.png)

Knife by run length (k-th consecutive knife week, Binance 2017–2026,
129 knife weeks total; `scripts/knife.py` prints both venues):

| Run k | New low in 28d | n | Median +30d |
|---|---|---|---|
| 1 | 87.4% | 87 | +1.9% |
| 2 | 83.3% | 24 | +2.6% |
| 3 | 77.8% | 9 | −11.8% |
| 4 | 100% | 2 | −9.7% |
| 5+ | 85.7% | 7 | −26.5% |

The new-low rate does not fall with run length, but the long-run
cells are too thin to prove it: all 7 Binance k≥5 weeks are one
episode (2022-05-06..2022-06-17, the Terra collapse leg), not
independent cases. Bitstamp 2014–2026 has 159 knife weeks and still
only n=2 at k≥5 (2022-05-06, 2022-06-17); longer history adds no
independent long runs. The solid statistic is the first week:
87.4% (n=87) Binance, 83.9% (n=112) Bitstamp.

![Knife new-low rate by run length](charts/knife_run_length.png)

Knife probability by condition (`scripts/knife_conditions.py`,
`scripts/knife_chart.py`; Binance 2017–2026 first-knife weeks).
Depth, duration and cheapness barely move the rate. What moves it:
whether the predicted low already printed. 87.4% is "a new low
within 28 days", and in 60 of 87 cases it prints in the first week;
once it has printed, ANOTHER low in days 8–28 is 53.3% — a coin flip.

| Условие | Вероятность нового минимума | n | Медиана +30д |
|---|---|---|---|
| **Без условий** |  |  |  |
| Первая неделя ножа, Binance | 87.4% (76/87) | 87 | +1.9% |
| Первая неделя ножа, Bitstamp | 83.9% (94/112) | 112 | +2.6% |
| **Какая неделя ножа подряд** |  |  |  |
| 2-я неделя серии | 83.3% (20/24) | 24 | +2.6% |
| 3-я неделя серии | 77.8% (7/9) | 9 | −11.8% |
| 4-я неделя серии | 100.0% (2/2) | 2 | −9.7% |
| 5-я и дальше (один эпизод 2022) | 85.7% (6/7) | 7 | −26.5% |
| **Глубина падения от пика 364д** |  |  |  |
| −10…−30% | 87.5% (35/40) | 40 | +1.8% |
| −30…−50% | 87.0% (20/23) | 23 | +4.7% |
| Глубже −50% | 87.5% (21/24) | 24 | +2.0% |
| **Длительность и дешевизна** |  |  |  |
| Падение идёт 6+ недель | 86.0% (49/57) | 57 | +1.9% |
| Биткоин дешёвый, зона ≥2/4 | 77.8% (7/9) | 9 | +7.3% |
| Цена ниже стоимости LTH | 75.0% (6/8) | 8 | +8.9% |
| **Минимум уже напечатался** |  |  |  |
| Ещё один минимум, дни 8–28 | 53.3% (32/60) | 60 | +2.0% |
| Ещё один минимум, дни 8–56 | 62.7% (37/59) | 59 | +2.1% |
| Глубина <−45% и минимум был, дни 8–28 | 60.9% (14/23) | 23 | +2.2% |

![Вероятность нового минимума при закрытии недели в нижней трети, по условиям](charts/knife_probabilities.png)

Часовой нож мгновенно не определяется (`scripts/hourly_knife.py`,
Binance hourly 2017–2026, ворота по предыдущему завершённому дню,
первое срабатывание на 28 дней). Час закрылся в нижней трети своего
диапазона внутри ворот: новый минимум ниже минимума этого часа за
28 дней в 98.0% случаев — но это артефакт определения. Минимум одного
часа — тривиальная планка, база без сигнала (любой час в воротах)
даёт 97.1%. Недельный нож силён тем, что пробивает минимум целой
недели. На честной планке — ниже минимума предыдущих 28 дней —
часовой нож даёт 42.2% против базы 45.1%, то есть хуже случайного часа
в воротах. Стрики 2–3 часа и loc<0.2 — то же или хуже. Шесть часов
подряд: 73.3% ниже минимума пред. 28д, но n=15 эпизодов за 9 лет.
Закрытие ниже минимума предыдущих 24 часов добавляет ~5 п.п. к базе.
Мгновенного детектора ножа нет, ждать пятницу надо по-прежнему.

| Гипотеза: час в воротах → ждём новый минимум за 28д | Confidence: ниже минимума часа | Ниже минимума пред. 28д | n | Медианный результат +30д | Пропущенный рост |
|---|---|---|---|---|---|
| Час закрылся в нижней трети диапазона (loc<0.33) | 98.0% (100/102) | 42.2% (43/102) | 102 | +1.9% | +9.4% |
| 3 таких часа подряд | 100.0% (92/92) | 43.5% (40/92) | 92 | +2.4% | +8.2% |
| 6 таких часов подряд | 100.0% (15/15) | 73.3% (11/15) | 15 | +1.8% | +2.6% |
| loc<0.33 и закрытие ниже минимума пред. 24ч | 100.0% (88/88) | 50.0% (44/88) | 88 | +1.5% | +9.3% |
| База: любой час в воротах, без сигнала | 97.1% (99/102) | 45.1% (46/102) | 102 | +1.8% | +8.3% |

Signal bar used throughout: ≥75% success, n≥20, checked on holdout.
Only the knife detector clears it.

## Daily candles do not determine the turn earlier (`scripts/daily_turn.py`)

Binance daily 2017–2026, inside a fall, outcome = no new low in 28d
and higher close at +30d. Daily loc>0.67 after a knife day: 37.9%
(33/87), missed +7.4%. Two such days: 43.5% (30/69). Two green days
after a new low: 33.3% (14/42). Close above prior day high: 38.6%
(17/44). Bullish engulfing: 43.9% (29/66). All daily rules 33–45%,
worse than a coin flip. Weekly loc>0.67 without the value-zone
filter is the same 44.9% (22/49): the weekly edge is the value-zone
filter on n=11, not the timeframe.

Daily top-third deeper (`scripts/daily_top_third.py`, round 21): every
variant with n≥20 is 37–49% — loc>0.67 + value zone 46.2% (6/13),
depth ≤−45% 44.4% (16/36), 2d streak 43.5% (30/69), loc>0.8 + zone
50.0% (6/12); 2023+ holdout 26–48%. Current-conditions cell (weekly
knife + early low printed + daily loc>0.67): 40.4% (23/57), missed
+4.0%, adverse −5.8%. Earlier than weekly, coin-flip confidence:
info marker, not a signal.

Combinations (`scripts/combos.py`, round 22): volume+RSI, volume+daily
top-third, loc>0.67+RSI, volume+premium, volume+funding cross, triple
with value zone. No combo clears 60% with n>=20. Best: daily loc>0.67 +
RSI>50 53.3% (32/60), missed +14.2%; volume + RSI>50 50.0% (33/66);
volume + funding cross within 48h 50.0% (15/30). Oversold filters hurt:
volume + RSI<35 24.2% (8/33), loc>0.67 + RSI<35 13.6% (3/22) — RSI low
means the fall is not done. Volume + same-day top-third 39.3% (35/89),
same as top-third alone. Triple with zone 46.2% (6/13).

Brute force (`scripts/brute_force.py`, round 23): all 2- and 3-feature
AND combos of 29 daily features (loc, RSI, MACD, volume, premium,
funding, value zone, depth, duration, early low) = 4,060 combos,
771 with train n>=20. Ranked on train 2017-2022 only, holdout
2023-2026 reported untouched. Best train combo 63.0% (17/27,
loc>0.67 + MACD rising + daily taker-buy >1.5x 30d mean), holdout
27.8% (5/18). Top-20 holdout range 25.0-57.1%, at/below the 42.8%
holdout base rate. Zero combos survive Benjamini-Hochberg q<0.05;
observed p<0.05 count 19 vs 39 expected by chance. Good signal set
(train>=65%, holdout>=60%, Bitstamp within 10pp): none. The recurring
ingredient is high daily taker-buy volume with momentum already
underway, missed growth +11% to +25% — late entry, overfit shape.

LTH combinations (`scripts/lth_combos.py`, round 24): 6 base signals
(daily loc>0.67, volume spike, funding cross, weekly interest,
RSI>50+volume, knife early-low) x 9 LTH features (price vs LTH
realized <0.9/1.0/1.1, LTH supply 30d rising/falling, LTH SOPR 1w <1,
STH>LTH realized, STH/LTH>1.2, price<realized; Bitview + CoinMetrics).
No Binance combo clears >=60% with n>=20 and holdout >=55% (0/54).
Bitstamp's one borderline row, RSI>50+volume+STH>LTH 60.0% (21/35),
is 58.3% (21/36) on Binance, STH>LTH retains 36/41 base fires
(near-always true in a fall), missed +17.6%, median +90d -7.6% —
the r23 momentum combo, not an LTH effect. LTH alone times nothing:
first cross below LTH cost 20.0% (1/5), below realized 16.7% (1/6),
first LTH SOPR<1 35.0% (7/20), LTH supply turning rising 40.7%
(11/27). Price<LTH-cost filters show large +90d medians (+24..+31%)
on n=7-14 with holdout n=0-1 — no 2023+ episode traded below LTH
cost until Dec 2026, untested in the current regime. Best real-n
lift: volume + LTH SOPR<1 51.3% (20/39), holdout 53.8% (7/13), vs
volume alone 42.1% (40/95). Lagging LTH 1 extra day changes best
combos by 1-4pp.

Threshold sensitivity (`scripts/threshold_sensitivity.py`, round 25):
the five formerly-untested live choices, all verdicts keep current.
Hyperliquid hourly capitulation proxy >=24h negative: win30 73.7%
(14/19, 7 clusters, HL 2023-05..2026-12), 12h = base rate, 36/48h
n=7/3. Premium streak trigger: strict72 40.1% at 3h (604/1507),
44.5% at 12h, 46.0% at 24h, but conf28/win30 flat-to-worse and
missed growth +12.1% -> +15.7%. Knife gate: MA leg never binds in
OR; gate-free loc-only 87.5% vs current 87.4% Binance — gate trades
recall for fewer alerts, no precision gain; -5% OR dominates coverage
at flat precision inside noise. Value-zone thresholds largely
untestable at n=11/23; MVRV and price/realized checks near-duplicate.
Cross max age 48h: no outcome decay 0-72h, 48h is outage knee.

Volume duration (`scripts/volume_duration.py`, round 26): every
duration 1-24h plus 32/48/60/72h, consecutive runs and cumulative
windows, knife gate dedup 28d plus all-hours 2020+. Consecutive
>2x runs never lasted 8h in 2017-2026 (max 6h, once; 8-72h rows
n=0) — spike hours enter the previous-24h mean and raise the bar.
Gate strict72: 1h 39.2% (38/97), 2h 40.2% (33/82), 3h 45.5%
(20/44), 4h 50.0% (9/18). Cumulative taker-buy >2x expected
(baseline = 24h before window) peaks at 17h: strict72 65.2%
(43/66), holdout 75.9% (22/29), missed +6.2%; cum16h 62.1%,
cum48h 61.4% holdout 56.0%. But conf28 (no new low 28d + higher
+30d) at those windows is 42.4-49.1%, holdout 41.4-48.3%, and no
duration cell with n>=20 reaches conf28 >=55%. Sustained double
volume says no new 72h low, not no new low in 28d. No live
threshold change.

Fear & Greed (`scripts/fear_greed.py`, round 27): alternative.me
daily index 2018-2026, knife gate dedup 28d, conf28 = no new low
28d + higher +30d, base rate on gate days 40.5%. First entry below
10/15/20/25: conf28 33.3% (3/9), 39.1% (9/23), 35.7% (10/28),
37.8% (14/37). Days in extreme fear 3/5/7/14: 27.6-50.0%, n<=29.
Exit cross above 20/25: 29.6% (8/27), 38.5% (15/39). Rise +10/+20
pts from 28d low: 36.1% (13/36), 25.8% (8/31). As a filter it
hurts or does nothing: funding cross + F&G<25 conf28 40.0% (6/15)
vs 48.5% (16/33) alone (dedup-28d daily entry), cumulative volume
17h + F&G<25 48.1% (13/27) vs 48.4% (30/62). No rule reaches 60%
with n>=20. Extreme fear is a coincident description of the fall,
not an entry or attention signal. Reading Dec 7, 2026: 6.

New ideas (`scripts/new_ideas.py`, round 28; plan, hypotheses and
full results in [`plan.md`](plan.md)): Coinbase volume/share
daily+hourly, Gate OI reset + long liquidations (2023-10+ only),
Deribit DVOL, DefiLlama stablecoin supply, CoinMetrics exchange
netflows/active addresses. Nothing clears 60% conf28 with n>=20.
Best cells 61.5% at n=13 each: stablecoin supply +2%/30d
(holdout 66.7% 4/6) and Coinbase daily volume >3x 30d mean up day
(holdout 66.7% 2/3) — candidates, not signals. Coinbase hourly
share >1.5x 48.6% (34/70), net outflows 43-46%, liquidation
flush 34.8%/20.0%, DVOL cross 80 20.0%. Data gaps: ETF flows
(no keyless full history; Farside HTML behind UA blocking,
xoomar API from 2026-08-20, 3 funds), put-call skew (no keyless
history). No live change.

Money flows as trend change (`scripts/flow_trend.py`, round 29;
write-up and tables in [`flow_trend.md`](flow_trend.md)): the same
US spot ETF net flows, exchange netflows and USDT+USDC supply
growth as round 28, scored as Weinstein stage-turn callers instead
of dip entries. First crossing, 4-week dedup, 1-day lag, right-way
rate vs the base rate, permutation p, turn precision and recall,
holdout. 28 variants. None clears the bar (right-way clearly above
base, n>=20, p<0.05 after the variant count, both halves). The two
p<0.05 cells are the chance count: ETF weekly outflow z<-1.5 as a
bear signal (p4=0.02, n=9, 0/3 then 5/6) and an exchange
inflow-streak bear read (p12=0.03, n=18, OOS 1/5). Best candidate:
stablecoin 4-week growth flipping positive, 77% right at 4w vs 54%
base, turn precision 31% vs 12%, both halves (3/4, 7/9), but n=13
and mean-return p=0.28 — same class as round 28's stablecoin
+2%/30d cell. ETF flows follow price; exchange netflows sit within
about 7pp of base. State, not a turn call: 4-week stablecoin growth
negative -> fwd 4w -1.8% (up 46%, n=112) vs positive +5.8% (up 57%,
n=323). Week ending 2026-12-04: Stage 4, six-week ETF outflow
streak (2 precedents), stablecoin supply contracting. No flow alert.

CVDD as a buy signal (`scripts/cvdd_bottom.py`, round 30; write-up and
tables in [`cvdd_bottom.md`](cvdd_bottom.md)): Willy Woo's Cumulative
Value-Days Destroyed (cumulative coin-days-destroyed x price over market
age x 6,000,000; Bitview `cvdd`/`price_close`, CC BY 4.0, 2010-12 to now;
BGeometrics' free tier only has 4 years and a different scale). Weekly
Sunday close, first crossing, 4-week dedup, base-rate control, binomial p,
pre/post 2023. 8 rules: touch (close <= CVDD), zone entries at 1.10/1.20/
1.30 x CVDD, ratio below its expanding 5th/10th percentile, and zone +
close above the 10-week MA. 30 scored cells. Nothing clears the bar (75%,
n>=20, holding OOS): the largest n is 11 and the three real cycle bottoms
(2015, 2018, 2022) only came within 14%/10%/4% of CVDD, never below it. Zone
entries are 100% on 2-6 events (p 0.05-0.47), the percentile rules are at
base rate out to 26 weeks (50-60% vs 56-63%) with -45...-56% drawdowns
before the bar. Pattern, not tested edge: the constant was calibrated on old
lows. Week ending 2026-12-06: ratio 0.919, first weekly close below CVDD in
the history (low 0.866 on 2026-12-05); touch/Z10/Z20 fired, close still
below its 10-week MA (Stage 4). No precedent for a close below the line.

## RSI / MACD as entry filters (`scripts/rsi_macd.py`)

Daily RSI(14) / MACD(12,26,9) on Binance closes, value from the last
completed day at each hourly signal.

| Rule | Result | n |
|---|---|---|
| Funding capitulation cross → higher in 30d | 72.5% (79/109), median +4.5% | 109 |
| Cross + RSI < 30 | 62.5% (5/8), median +1.1% | 8 |
| Cross + RSI < 35 | 66.7% (10/15), median +2.7% | 15 |
| Cross + MACD histogram > 0 | 81.0% (47/58); holdout ≥2023: 70.6% (24/34) vs 67.8% (40/59) unfiltered | 58 |
| Cross + MACD histogram rising | 68.3% (43/63) | 63 |
| Coinbase premium 24h → strict reversal B 72h | 46.0% (133/289) | 289 |
| Premium 24h + RSI < 30 / RSI > 50 | 50.0% (4/8) / 45.9% (79/172) | 8 / 172 |
| RSI(14) first day < 30 → higher in 30d | 51.4% (18/35); holdout 45.5% (5/11) | 35 |
| Hourly MACD cross in a dip: share of low→+72h move already gone | median 71% (p25 42%, p75 123%) | 983 |

Median daily RSI at the funding cross is already 46.6 — demanding
RSI < 30 selects the fires still falling. The MACD>signal filter's
edge is pre-2023 (95.8%, 23/24); on holdout it adds ~3pp and cuts
half the fires.

## Scripts

```bash
python3 scripts/knife.py --csv data/knife_weeks.csv
python3 scripts/knife_conditions.py   # knife rate by depth/duration/zone/early low
python3 scripts/knife_chart.py        # knife probability table + chart (matplotlib)
python3 scripts/daily_turn.py         # daily-candle turn rules vs weekly
python3 scripts/hourly_knife.py       # hourly knife vs weekly knife
python3 scripts/allocation.py --csv data/allocation_episodes.csv --sweep --cost-basis
python3 scripts/depth_sweep.py        # entry-depth table + 2 charts
python3 scripts/latency.py
python3 scripts/signal_latency.py --chart charts/signal_latency.png
python3 scripts/interest.py            # --source binance for 2017+ variant
python3 scripts/funding.py
python3 scripts/premium_volume.py      # --start-year to shorten the window
python3 scripts/rsi_macd.py            # RSI/MACD filters + MACD latency
python3 scripts/tldr_table.py          # TLDR table, uniform metrics per row
python3 scripts/daily_top_third.py    # daily top-third deeper (round 21)
python3 scripts/combos.py              # signal combinations (round 22)
python3 scripts/brute_force.py         # all 2-3 feature combos, overfit guards (round 23)
python3 scripts/lth_combos.py          # signals x LTH metrics (round 24)
python3 scripts/threshold_sensitivity.py # untested-choice sensitivity (round 25)
python3 scripts/volume_duration.py    # volume duration 1-72h (round 26)
python3 scripts/fear_greed.py         # Fear & Greed thresholds/exits/combos (round 27)
python3 scripts/new_ideas.py          # Coinbase vol/share, OI, liq, DVOL, stablecoins, flows (round 28)
python3 scripts/flow_trend.py         # ETF, exchange, stablecoin flows as trend change (round 29; needs numpy, pandas)
python3 scripts/cvdd_bottom.py        # CVDD touch / zone / percentile as buy signal (round 30; needs numpy, pandas)
python3 scripts/charts.py --out charts # audit charts (needs matplotlib)
python3 scripts/cost_basis_chart.py  # price vs realized/LTH/STH cost basis
python3 scripts/lth_history_chart.py  # price vs LTH, full history episodes
python3 scripts/volume_bounce_chart.py # Dec 4-7 2026 hourly taker-buy volume audit
```

- `tldr_table.py` — prints the TLDR table: every hypothesis (signals,
  RSI/MACD filters, entry methods) with confidence, n, median result,
  missed growth, computed from the rules below.
- `knife.py` — weak weekly close vs new low; run-length and drawdown-depth
  splits; loc>0.67 control. Bitstamp BTC/USD from 2014, Binance BTCUSDT
  from 2017.
- `hourly_knife.py` — hourly loc<0.33 in the gate (streaks, loc<0.2,
  close below prior-24h low) vs new low in 28d, with gate-hour base
  rate; Binance hourly 2017–2026. Verdict: noise, no instant detector.
- `allocation.py` — ladder of limit levels vs weekly DCA vs lump sum.
  Episode = first close ≤62% of trailing 364-day max (`--anchor`),
  total `--total` (default 100000, article example size). `--cost-basis`
  adds STH/realized/LTH and MVRV-band ladders (CoinMetrics + Bitview).
- `depth_sweep.py` — same allocation test swept over entry depth
  (−20%..−80% from 364-day peak): table, `depth_vs_method.png`,
  and net-worth median curves for the −50% anchor
  (`networth_history_minus50.png`). Needs matplotlib for charts.
- `latency.py` — how much of the bounce a loc>0.67 turn signal misses;
  entry price vs episode low for lump / ladder / turn-signal entries.
- `signal_latency.py` — missed bounce / adverse-after / share-of-move /
  forward returns for funding cross, weekly loc>0.67, interest returned,
  knife close, Coinbase premium 24h; regenerates
  `charts/signal_latency.png` (matplotlib).
- `interest.py` — loc>0.67 + value zone (MVRV, Puell, supply in profit,
  price vs realized price; CoinMetrics + Bitview).
- `funding.py` — Binance perp funding: capitulation cross, deep-negative,
  above-baseline streaks. Monthly dumps from data.binance.vision.
- `premium_volume.py` — Coinbase premium streaks and Binance taker-buy
  volume spikes, hourly.

## Definitions

- Weeks are Sat–Fri built from UTC daily bars. Incomplete week excluded.
- `loc = (close − week_low) / (week_high − week_low)`.
- Knife gate: close ≤ −10% from trailing 364-day max close, OR close below
  a falling 210-day MA. Trailing data only, no lookahead.
- Allocation value includes unspent cash at par. Ladder fills assume
  execution exactly at the level on a daily-low touch.
- Funding entry = spot close of the hour at/after the signal; win = forward
  return > 0. First-completion counting.

## Data sources (all keyless)

Binance spot/funding (data-api.binance.vision, data.binance.vision dumps),
Bitstamp public API, Coinbase Exchange public API, CoinMetrics community,
Bitview. Every request sends a non-default User-Agent; bare urllib UA is
403-blocked by several of these endpoints.

## Caveats

- Allocation episodes: n=10 at the −38% anchor, n=1–8 at deep
  anchors (−50% and below; n=1 at −80%). Interest signals: n=11–23 depending on venue
  and zone construction. Knife run-length cells beyond k=2: n=2–11,
  and Binance k≥5 (n=7) is a single episode (May–Jun 2022), so the
  long-run cells are not independent evidence.
- No fees, spread, or slippage anywhere.
- UTC daily closes differ from any single venue's close; loc near the 0.33
  threshold can flip on venue choice.
- Part of the ladder's edge is unspent cash in episodes that kept falling
  (median deployed ~60%).
- Past episodes cluster in a few bear markets; they are not independent draws.

## Charts

`charts/` — one audit chart per hypothesis (price history, every signal
case marked and colored by outcome, n and headline rate on-chart):
`knife.png`, `knife_run_length.png` (new-low rate by run length k,
n labels, median +30d line, single-episode caveat on-chart),
`interest.png`, `allocation.png`, `funding.png`,
`premium.png`, `volume.png`, `signal_latency.png` (missed bounce
and adverse-after per entry signal, Russian labels), plus net-worth curves for the $100,000
example: `networth_current.png` (from first close <=60,000, 2026-11-20),
`networth_history.png` (median + IQR over 10 episodes at the −38%
anchor, aligned by days since start) and
`networth_history_minus50.png` (8 episodes at the −50% anchor, DCA 5w
highlighted). `depth_vs_method.png` is the entry-depth chart: median
+180d per method vs fall depth at start, n under each point, red line
at the current −54%. Regenerate with
`python3 scripts/charts.py --out charts` and
`python3 scripts/depth_sweep.py` (both require matplotlib). `cost_basis.png` — price vs realized/LTH/STH holder cost basis, last 180 days (`scripts/cost_basis_chart.py`).

![Нож: все недели закрытия в нижней трети, случаи отмечены по исходу](charts/knife.png)

![Интерес вернулся: недели верхней трети и зона дешёвого биткоина](charts/interest.png)

![Фандинг: капитуляция шортов, случаи отмечены по исходу](charts/funding.png)

![Премия Coinbase: случаи отмечены по исходу](charts/premium.png)

![Объём покупок: всплески, случаи отмечены по исходу](charts/volume.png)

![Способы входа на $100 000: эпизоды и медианы](charts/allocation.png)

![Стоимость портфеля, текущий эпизод с 20 ноября 2026](charts/networth_current.png)

![Стоимость портфеля, медиана 10 эпизодов старта на −38%](charts/networth_history.png)

![Цена против стоимости держателей: realized price, LTH и STH realized, последние 180 дней. Цена ниже стоимости долгосрочных и средней стоимости всех монет. Скрипт: `scripts/cost_basis_chart.py`.](charts/cost_basis.png)

*Цена против стоимости держателей: realized price, LTH и STH realized, последние 180 дней. Цена ниже стоимости долгосрочных и средней стоимости всех монет. Скрипт: `scripts/cost_basis_chart.py`.*

Цена ниже стоимости долгосрочных держателей — редкий эпизод, за всю историю их пять (`scripts/lth_history_chart.py`, цена CoinMetrics с 2010 года, LTH realized Bitview; краткие возвраты выше LTH до 60 дней эпизод не заканчивают). Возврат к LTH занимал от 133 до 294 дней, глубина от −25% до −47%. Текущий эпизод начался 4 декабря 2026, глубина пока −10.4%, цена на 6 декабря 46 639 против LTH 47 792, то есть −2.4%. Вывод простой: LTH — контекст оценки, а не уровень тайминга или поддержки: четыре прошлых эпизода длились 133–294 дня при глубине −25…−47%, первый уход ниже LTH давал confidence 20.0% (1/5), а текущий эпизод пока мелкий.

| Эпизод ниже LTH | Длительность | Дней ниже | Макс. глубина | Возврат выше LTH |
|---|---:|---:|---:|---|
| 2011-11-11 — 2012-04-12 | 154 дн | 110 | -47.0% (2011-11-18) | 2012-04-13 по 4.93 |
| 2015-01-03 — 2015-10-23 | 294 дн | 291 | -41.6% (2015-01-14) | 2015-10-24 по 284 |
| 2018-11-20 — 2019-04-01 | 133 дн | 132 | -27.9% (2018-12-15) | 2019-04-02 по 4,904 |
| 2022-06-18 — 2023-01-13 | 210 дн | 143 | -25.2% (2022-11-09) | 2023-01-14 по 21,011 |
| 2026-12-04 — 2026-12-06 | 3 дн | 3 | -10.4% (2026-12-05) | ещё не вернулся |

![BTC против LTH realized: вся история возвратов к стоимости долгосрочных держателей, красные полосы — цена ниже LTH. Скрипт: `scripts/lth_history_chart.py`.](charts/price_vs_lth_history.png)

*BTC против LTH realized, вся история, лог. шкала. Красные полосы — эпизоды ниже стоимости долгосрочных держателей. Скрипт: `scripts/lth_history_chart.py`.*


## Data files

- `data/knife_weeks.csv` — every Binance knife week: date, close, low/high,
  loc, run length, new-low flag, +30d/+90d returns.
- `data/allocation_episodes.csv` — all 10 episodes × strategies: deployed,
  average entry, value at +90d/+180d.
- `data/flow_trend_events.json` — round 29 per-signal event study
  (regenerated by `scripts/flow_trend.py`).
- `data/flow_trend_summary.txt` — stdout of that run, 2026-12-09.
- `data/cvdd_events.json` — round 30 per-rule CVDD events and results
  (regenerated by `scripts/cvdd_bottom.py`).
- `data/cvdd_summary.txt` — stdout of that run, 2026-12-09.
