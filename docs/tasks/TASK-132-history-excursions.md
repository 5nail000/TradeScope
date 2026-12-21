# TASK-132 — Ценовые MAE/MFE закрытых позиций

## Результат

Done · локальная проверка MVP · [HISTORY-15](../research/history-excursions-results.md) · [FR-MAE-001–003](../specification/03-functional-requirements.md) · [TEST-MAE-001](../specification/20-traceability.md#test-mae-001). Владелец может выбрать прибыльные позиции и проверить экстремумы по исходным тикам.

## Границы

[История закрытий](../research/history-closed-results.md), [excursion-v2](../analytics/mae-mfe.md), [TICKS-04](../research/tick-excursion-results.md). Один учебный профиль v2, один вход, постоянная база. Риски ошибки — подмена полного ряда несколькими ценами ордера, потеря второго тика за миллисекунду, отсечение входа фильтром дат и отбор по брутто. Открытые позиции, денежная траектория, новые ADR, MT5, приватные данные и VPS вне задачи.

## Критерии завершения

- [x] Сверены SELL по Ask 50/300 пунктов и BUY по Bid 25/40, цены, метки и порядок.
- [x] Без T4 видны только наблюдаемые 10/300. Проводки сохранены. Различимы ноль, отсутствие тиков и неизвестный пункт.
- [x] Полное покрытие в пунктах 3/6 и 2/3 у прибыльных. Фильтр дат сохранил оба экстремума при частичном выходе.
- [x] Проверены RU/EN, обе темы, узкий экран, статусы и локальные ссылки.

## Проверки

| Команда | Условия и цель | Получено |
|---|---|---|
| `python -m unittest discover -s experiments/python -p test_history_excursions.py` | Python 3.14, синтетика, данные карточки, границы и отказы | 10 из 10 |
| В `experiments/python/` выполнить `python -m unittest test_history_prices test_history_spreads test_history_quotes test_execution_costs test_history_shift test_shift_revisions test_latency_lab test_order_timing test_tickmill_dashboard test_fill_latency test_evidence test_positions test_close_by test_audit_math test_tick_excursions test_tick_revision test_tick_version_metrics test_history_excursions` | Регрессия с новым набором | 162 из 162, включая 10 выше |
| Из той же папки в проектной .venv выполнить `python -m unittest test_adaptive_excursions test_adaptive_hits` | NumPy, контроль ускоренного расчёта | 10 из 10 |
| Из корня `node --test prototype/tests/*.test.cjs` и `node prototype/scripts/build.cjs --check` | Node.js 26 | 58 из 58, сборка совпала |
| `node prototype/tests/history-excursions-browser.cjs --preview` и [сценарии TASK-131](TASK-131-history-legs.md) без флага | Edge без сети, локальный Playwright через NODE_PATH, новый пример при ширине 1360, 768 и 360 пикселей | 8 из 8 |
| `python experiments/python/document_checks.py` и `git diff --check` | Документация и пробелы, новые файлы проверены отдельно | Пройдено |

## Передача

- В `experiments/python/` — `history_excursions.py`, `test_history_excursions.py`, `tick_excursions.py`, `metric_boundaries.py`, `tickmill_dashboard.py`.
- В `prototype/` — `src/pages/history.js`, `src/pages/history-excursions.js`, `src/styles/history.css`, `tests/history-excursions-browser.cjs`, `tests/order-timing-browser.cjs`.
- Задача и результаты, [метод](../analytics/mae-mfe.md), [прослеживаемость](../specification/20-traceability.md), [MT5 Guide](../research/mt5-guide.md), README [прототипа](../../prototype/README.md) и [опытов](../../experiments/README.md), [статус](../../PROJECT_STATUS.md), [история](../../CHANGELOG.md).

Далее построить распределение на сопоставимой серии одного символа. Проверить исключение неполных рядов и переход к позиции из выбранного диапазона.
