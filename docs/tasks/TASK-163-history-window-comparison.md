# TASK-163 — Сравнение исполнения с базовым периодом

## Результат

Done · локальная проверка MVP · [HISTORY-46](../research/history-window-comparison-results.md) · [FR-LAT-006/007, FR-DASH-005](../specification/03-functional-requirements.md). В разборе исполнения рядом видны база и выбранное окно, покрытие, P50, P90, P95, P99 и доли от 500 и 1000 мс. Изменения показаны в миллисекундах и процентных пунктах. Можно открыть ордера каждого периода, превышения и исключения без смены результата сравнения.

## Границы

Только синтетическая история v2, метод [shift-lab-v1](../analytics/execution-degradation.md). Без внешних подключений, доступа к приватным снимкам и изменения ADR. Фиксированные серии рыночных входов. Совпадения Magic недостаточно для сравнения. Сведения о запросе и причине задержки неизвестны.

## Критерии завершения

- [x] На полных окнах получены +935 мс и +100 п.п. от 500 мс. При 19/20 разности скрыты. Проверены переходы к базе, ордерам окна и исключениям.
- [x] Проверены разбор базы и окна, отдельное событие, исключения и отсутствие сравнений при пропусках.
- [x] Проверены RU/EN, узкий экран, локальные ссылки и уникальность ID.

## Проверки

| Команда | Условия | Получено |
|---|---|---|
| В `experiments/python` выполнить `python -m unittest test_history_lab test_history_shift test_latency_lab test_history_spreads test_history_prices test_shift_revisions` | Python 3.14 | 42 из 42 |
| `node --test prototype/tests/*.test.cjs`, `node prototype/scripts/build.cjs --check` | Node.js 26 | 100 из 100, сборка совпала |
| `python experiments/python/history_lab.py` и повторно с `--check` | Локальная сборка | 5 файлов совпали |
| `node prototype/tests/history-shift-browser.cjs` и аналогично lab, overview, prices, spreads | Edge, Playwright, без сети, RU/EN | 5 из 5 |
| `python experiments/python/document_checks.py`, `git diff --check` | Новые файлы проверены отдельно | Пройдено |

## Передача

- Изменены `prototype/src/analytics/history-orders.js`, `prototype/src/pages/history-shift.js`, `prototype/src/pages/history.js`, `prototype/src/styles/history.css`, `prototype/tests/history-orders.test.cjs`, `prototype/tests/history-shift-browser.cjs`, `prototype/tests/history-lab-browser.cjs`.
- Задача и результаты, [метод](../analytics/execution-degradation.md), [прослеживаемость](../specification/20-traceability.md), [MT5 Guide](../research/mt5-guide.md), README [прототипа](../../prototype/README.md) и [опытов](../../experiments/README.md), [статус](../../PROJECT_STATUS.md), [история](../../CHANGELOG.md).

Далее TASK-164 / HISTORY-47. Разложить наблюдаемое снижение Balance и Equity от пика до минимума на проводки и изменение разницы Equity и Balance. Сверить границы, показать разрывы и переход к позициям.
