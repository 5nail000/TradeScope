# TASK-153 — Ордера от 500 мс в сводке

## Результат

Done · локальная проверка MVP · [HISTORY-36](../research/history-thresholds-results.md) · [FR-DASH-005, FR-LAT-006/007](../specification/03-functional-requirements.md). Из дневной сводки и распределения открываются все измеренные ордера от 500 или 1000 мс. Отдельные столбцы гистограммы сохраняют непересекающиеся диапазоны.

## Границы

Только синтетическая история v2, метод [setup-fill-v1](../analytics/execution-latency.md). Без внешних подключений, доступа к приватным снимкам и изменения ADR. Проверяем описательные показатели. Правило устойчивого сдвига не меняется.

## Критерии завершения

- [x] Проверено совпадение списков от 500 и 1000 мс с долями 4/21 и 2/21 при двух ордерах в диапазоне 500–999 мс.
- [x] Сверены знаменатели и исключения, переход к ордерам и возврат в обзор.
- [x] Проверены RU/EN, узкий экран, локальные ссылки и уникальность ID.

## Проверки

| Команда | Условия | Получено |
|---|---|---|
| [Python из TASK-152](TASK-152-history-booked.md) | Python 3.14 и .venv с NumPy | 233 + 10 прошли |
| `node --test prototype/tests/*.test.cjs`, `node prototype/scripts/build.cjs --check` | Node.js 26 | 91 из 91, сборка совпала |
| `node prototype/tests/history-overview-browser.cjs` и остальные 12 синтетических сценариев [TASK-152](TASK-152-history-booked.md) без флага | Edge без сети, Playwright, 1360, 768 и 360 пикселей | 13 из 13 |
| `python experiments/python/document_checks.py`, `git diff --check` | Новые файлы проверены отдельно | Пройдено |

## Передача

- В `prototype/` изменены `src/analytics/history-orders.js`, `src/pages/history-orders.js`, `src/pages/history.js`, `src/styles/history.css`, `tests/history-orders.test.cjs` и `tests/history-overview-browser.cjs`.
- Задача и результаты, [метод](../analytics/execution-latency.md), [прослеживаемость](../specification/20-traceability.md), [MT5 Guide](../research/mt5-guide.md), README [прототипа](../../prototype/README.md) и [опытов](../../experiments/README.md), [статус](../../PROJECT_STATUS.md), [история](../../CHANGELOG.md).

Далее TASK-154 / HISTORY-37. Показать, у каких Magic и инструментов сосредоточены задержки от 500 мс. Разделить входы, выходы, стороны и объёмы, сверить итог и возврат к выбору.
