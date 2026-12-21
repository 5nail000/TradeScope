# TASK-129 — Цена первого исполнения по окнам

## Результат

Done · локальная проверка MVP · [FR-EXEC-002 и FR-LAT-006/007](../specification/03-functional-requirements.md) · [TEST-EXEC-001](../specification/20-traceability.md#test-exec-001). Из окна задержек можно открыть движение цены и отклонение первой сделки от котировки.

## Границы

[HISTORY-11](../research/history-spreads-results.md) и [tca-side-v1](../analytics/transaction-costs.md). Учебные ордера v2. В Python сверить знаки, первое исполнение, покрытие и неизменность проводок. В интерфейсе показать источники цифр. Ошибки возможны при смешении направлений, замене первой цены на VWAP и суммировании медиан. Без MT5, приватной истории и новых ADR.

## Критерии завершения

- [x] При одинаковом +10 пт различаются движения +8 и +2 пт, остатки +2 и +8 пт.
- [x] Сверены BUY и SELL, частичные исполнения, пропуски и неоднозначное время.
- [x] Пройден маршрут от окна к ценам и обратно в RU/EN, обеих темах и на узком экране.

## Проверки

| Команда из корня | Условия и цель | Результат |
|---|---|---|
| `python -m unittest discover -s experiments/python -p test_history_prices.py` | Python 3.14, синтетика, знаки, покрытие, медианы | 7 из 7 |
| [Наборы TASK-128](TASK-128-history-spreads.md) | Те же 12 наборов Python, Node.js и `node prototype/scripts/build.cjs --check` | 107 и 55 тестов пройдены, сборка совпала |
| `node prototype/tests/history-prices-browser.cjs --preview` | Playwright, Edge без сети, 1360 и 360 пикселей, переходы и числа | Пройдено вместе с пятью предыдущими сценариями без флага |
| `python experiments/python/document_checks.py` | Ссылки и идентификаторы | Пройдено |

## Передача

[Результаты](../research/history-prices-results.md). Далее связать ежедневную сводку с исполнением по тем же ордерам и проверить возврат. Живой поток и реальные операции не проверялись.

- Расчёт в `experiments/python/` — `history_spreads.py`, `history_prices.py`, `test_history_prices.py`, `tickmill_dashboard.py`.
- В `prototype/` — `src/pages/history.js`, `src/pages/history-spreads.js`, `src/pages/history-prices.js`, `src/styles/history.css`, `tests/history-prices-browser.cjs`, `tests/order-timing-browser.cjs`.
- Документы — задача и результаты, [метод](../analytics/transaction-costs.md), [MT5 Guide](../research/mt5-guide.md), [прослеживаемость](../specification/20-traceability.md), README [опытов](../../experiments/README.md) и [прототипа](../../prototype/README.md), [статус](../../PROJECT_STATUS.md), [история](../../CHANGELOG.md).
