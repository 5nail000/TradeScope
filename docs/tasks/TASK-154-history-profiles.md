# TASK-154 — Задержки по Magic и инструментам

## Результат

Done · локальная проверка MVP · [HISTORY-37](../research/history-profiles-results.md) · [FR-DASH-005, FR-LAT-006/007](../specification/03-functional-requirements.md). В обзоре видны группы с задержками от 500 мс, число измерений, P50, P95 и доли по обоим порогам. Переход из строки сохраняет её инструмент, владельца, тип операции, сторону и объём.

## Границы

Только синтетическая история v2, метод [setup-fill-v1](../analytics/execution-latency.md). Без внешних подключений, доступа к приватным снимкам и изменения ADR. Проверяем описательные показатели. Правило устойчивого сдвига не меняется.

## Критерии завершения

- [x] Проверено, что 40/120 в обзоре дают 40/60 по входам и две страницы ордеров. При возврате восстановлены фильтры.
- [x] Сверены знаменатели и исключения, переход к ордерам и возврат в обзор.
- [x] Проверены RU/EN, узкий экран, локальные ссылки и уникальность ID.

## Проверки

| Команда | Условия | Получено |
|---|---|---|
| `node --test prototype/tests/*.test.cjs`, `node prototype/scripts/build.cjs --check` | Node.js 26 | 92 из 92, сборка совпала |
| `node prototype/tests/history-overview-browser.cjs`, аналогично history-orders-browser и history-day-browser | Edge без сети, Playwright, 1360, 768 и 360 пикселей | 3 из 3 |
| Python | Модули не менялись. Синтетические модели пересобраны в браузерных тестах | Полный набор повторно не запускался |
| `python experiments/python/document_checks.py`, `git diff --check` | Новые файлы проверены отдельно | Пройдено |

## Передача

- В `prototype/` изменены `src/analytics/history-orders.js`, `src/pages/history-orders.js`, `src/pages/history.js`, `src/styles/history.css`, `tests/history-orders.test.cjs` и `tests/history-overview-browser.cjs`.
- Задача и результаты, [метод](../analytics/execution-latency.md), [прослеживаемость](../specification/20-traceability.md), [MT5 Guide](../research/mt5-guide.md), README [прототипа](../../prototype/README.md) и [опытов](../../experiments/README.md), [статус](../../PROJECT_STATUS.md), [история](../../CHANGELOG.md).

Далее TASK-155 / HISTORY-38. Связать список задержек с котировками и ценой конкретного ордера в учебной серии. Проверить разные окна, пропуски и отсутствие подстановок для выходов.
