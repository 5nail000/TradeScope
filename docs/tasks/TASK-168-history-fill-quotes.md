# TASK-168 — Котировка перед исполнением в сводке дня

## Результат

Done · локальная проверка MVP · [HISTORY-51](../research/history-fill-quotes-results.md) · [FR-EXEC-002/003, FR-DQ-003](../specification/03-functional-requirements.md). В разделе качества показано число исполнений с опорой в цене и пунктах. Переход открывает сделку в позиции, её Bid и Ask, спред, возраст и отклонение. У выходов с пригодной парой можно перейти к исходному тику.

## Границы

Только синтетическая история v2, метод [tca-side-v1](../analytics/transaction-costs.md). Без внешних подключений, доступа к приватным снимкам и изменения ADR. Отдельные учебные опоры LAB-ENTRY для входов и LAB-1 для выходов. Цена запроса неизвестна.

## Критерии завершения

- [x] Для 5/7 исполнений доступны цены, для 4/7 пункты. Проверены фактическая сторона закрытия, переход к тику и сохранение нуля.
- [x] Сверены обе стороны сделки, неизвестный размер пункта, неоднозначность порядка и отсутствие котировок.
- [x] Проверены RU/EN, узкий экран, локальные ссылки и уникальность ID.

## Проверки

| Команда | Условия | Получено |
|---|---|---|
| В `experiments/python` выполнить `python -m unittest test_history_lab test_history_fill_quotes test_history_quotes test_execution_costs test_history_prices test_history_levels test_history_drawdown test_history_open test_history_sources test_ops_lab.OperationsTests.test_weekend_is_per_symbol test_history_money test_audit_math test_tickmill_dashboard` | Python 3.14 | 86 из 86 |
| `node --test prototype/tests/*.test.cjs`, `node prototype/scripts/build.cjs --check` | Node.js 26 | 101 из 101, сборка совпала |
| `python experiments/python/history_lab.py` и повторно с `--check` | Локальный комплект | 6 файлов совпали |
| `node prototype/tests/history-day-browser.cjs` и аналогично open, lab, quotes, prices, report | Edge, без сети, RU/EN | 6 из 6 |
| `python experiments/python/document_checks.py`, `git diff --check` | Новые файлы проверены отдельно | Пройдено |

## Передача

- Изменены `experiments/python/history_fill_quotes.py`, `experiments/python/test_history_fill_quotes.py`, `experiments/python/history_open.py`, `prototype/src/pages/history-quality.js`, `prototype/src/pages/history.js`, `prototype/src/styles/history.css`, `prototype/tests/history-day-browser.cjs`, `prototype/tests/history-open-browser.cjs`, `experiments/python/tickmill_dashboard.py`.
- Задача и результаты, [метод](../analytics/transaction-costs.md), [прослеживаемость](../specification/20-traceability.md), [MT5 Guide](../research/mt5-guide.md), README [прототипа](../../prototype/README.md) и [опытов](../../experiments/README.md), [статус](../../PROJECT_STATUS.md), [история](../../CHANGELOG.md).

Далее TASK-169 / HISTORY-52. Добавить в дневной пример ручное уточнение границ версии и обозначения SET на синтетических назначениях. Разделить периоды входа, сопровождения и выхода. Проверить журнал правок и неизменность исполнений.
