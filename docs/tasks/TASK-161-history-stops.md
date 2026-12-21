# TASK-161 — Пробой уровня в истории ордеров

## Результат

Done · локальная проверка MVP · [HISTORY-44](../research/history-stops-results.md) · [FR-LAT-005, FR-EXEC-002, FR-DQ-002](../specification/03-functional-requirements.md). В отдельной учебной сводке видны Buy Stop и Sell Stop, оценка после подхода и причины пропусков. Из сводки и списка исключённых ордеров открывается позиция с уровнями, котировками и первой сделкой.

## Границы

Только синтетическая история v2, метод [stop-observed-v1](../analytics/breakout-execution.md). Без внешних подключений, доступа к приватным снимкам и изменения ADR. Обычные OTC Stop в учебной модели с одной сделкой входа. Без подтверждения внутренней активации.

## Критерии завершения

- [x] Воспроизведены 80 мс после одного часа ожидания по Ask и Bid. При отсутствии подтверждений интервал N/A. Рыночные выходы учтены отдельно.
- [x] Сверены обе стороны, пропуски, смена уровня и исключение из рыночных интервалов.
- [x] Проверены RU/EN, узкий экран, локальные ссылки и уникальность ID.

## Проверки

| Команда | Условия | Получено |
|---|---|---|
| В `experiments/python` выполнить `python -m unittest test_history_stops test_stop_versions test_latency_lab test_tickmill_dashboard test_order_timing` | Python 3.14 | 34 из 34 |
| `node --test prototype/tests/*.test.cjs`, `node prototype/scripts/build.cjs --check` | Node.js 26 | 98 из 98, сборка совпала |
| `node prototype/tests/history-stops-browser.cjs`, аналогично для orders, overview | Edge без сети, Playwright, RU/EN, 1360, 768 и 360 пикселей | 3 из 3 |
| `python experiments/python/document_checks.py`, `git diff --check` | Новые файлы проверены отдельно | Пройдено |

## Передача

- Изменены `experiments/python/history_stops.py`, `experiments/python/test_history_stops.py`, `experiments/python/tickmill_dashboard.py`, `prototype/src/pages/history-stops.js`, `prototype/src/pages/history.js`, `prototype/src/styles/history.css`, `prototype/tests/order-timing-browser.cjs`, `prototype/tests/history-stops-browser.cjs`.
- Задача и результаты, [метод](../analytics/breakout-execution.md), [прослеживаемость](../specification/20-traceability.md), [MT5 Guide](../research/mt5-guide.md), README [прототипа](../../prototype/README.md) и [опытов](../../experiments/README.md), [статус](../../PROJECT_STATUS.md), [история](../../CHANGELOG.md).

Далее TASK-162 / HISTORY-45. Собрать автономный комплект синтетических страниц с единым стартовым экраном RU/EN. Сверить воспроизводимость, открытие без сети, отсутствие приватных данных и переходы к дневной сводке, риску, задержкам и пробою.
