# TASK-165 — Время ответа и история исполнения

## Результат

Done · локальная проверка MVP · [HISTORY-48](../research/history-response-results.md) · [FR-LAT-001/003/004, FR-TIME-001](../specification/03-functional-requirements.md). В каталоге появился пятый пример с двумя рыночными входами. Можно сравнить интервалы по истории с синхронным и асинхронным вызовами, проверить неподходящий ответ и конфликт времени. Чтения пинга и доставка аналитики показаны отдельно.

## Границы

Только синтетическая история v2, метод [setup-fill-v1](../analytics/execution-latency.md). Без внешних подключений, доступа к приватным снимкам и изменения ADR. Фиксированные серии рыночных входов. Границы запроса известны только в контрольном опыте. Причина задержки неизвестна.

## Критерии завершения

- [x] Интервалы 1000 и 5 мс по истории сохраняются при добавлении ответов 1020 и 1025 мс. Время доставки 2 с не изменяет ни одну пару значений.
- [x] Проверены вызов и ответ, конфликт, отсутствие связи с запросом, доставка аналитики и разделение чтений терминалов.
- [x] Проверены RU/EN, узкий экран, локальные ссылки и уникальность ID.

## Проверки

| Команда | Условия | Получено |
|---|---|---|
| В `experiments/python` выполнить `python -m unittest test_history_lab test_history_response test_latency_lab test_ping_lab test_history_shift test_history_stops test_order_timing test_tickmill_dashboard` | Python 3.14 | 49 из 49 |
| `node --test prototype/tests/*.test.cjs`, `node prototype/scripts/build.cjs --check` | Node.js 26 | 101 из 101, сборка совпала |
| `python experiments/python/history_lab.py` и повторно с `--check` | Синтетические данные | 6 файлов совпали |
| `node prototype/tests/history-lab-browser.cjs` и аналогично orders, overview, shift, stops | Edge, без сети, RU/EN | 5 из 5 |
| `python experiments/python/document_checks.py`, `git diff --check` | Новые файлы проверены отдельно | Пройдено |

## Передача

- Изменены `experiments/python/history_response.py`, `experiments/python/test_history_response.py`, `prototype/src/pages/history-response.js`, `experiments/python/history_lab.py`, `experiments/python/test_history_lab.py`, `experiments/python/tickmill_dashboard.py`, `prototype/src/pages/history-lab.html`, `prototype/src/pages/history.js`, `prototype/src/styles/history.css`, `prototype/tests/history-lab-browser.cjs`, `prototype/src/pages/history-orders.js`.
- Задача и результаты, [метод](../analytics/execution-latency.md), [прослеживаемость](../specification/20-traceability.md), [MT5 Guide](../research/mt5-guide.md), README [прототипа](../../prototype/README.md) и [опытов](../../experiments/README.md), [статус](../../PROJECT_STATUS.md), [история](../../CHANGELOG.md).

Далее TASK-166 / HISTORY-49. Проверить состояние источников в учебной дневной сводке. Разделить отсутствие сделок, закрытую сессию, пропуск тиков, явное отключение, потерю heartbeat и устаревший снимок. Сохранить исходные значения при недоступности обновления.
