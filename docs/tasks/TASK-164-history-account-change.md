# TASK-164 — Состав просадки по снимкам счёта

## Результат

Done · локальная проверка MVP · [HISTORY-47](../research/history-account-change-results.md) · [FR-DASH-004/005, FR-DQ-002](../specification/03-functional-requirements.md). На дневном графике раскрывается состав снижения от пика до минимума и любого изменения между соседними снимками. Видны проводки, их компоненты, остаток сверки Balance и изменение разницы Equity и Balance. Из строки сделки открывается ордер.

## Границы

Только синтетическая история v2, метод [account-drawdown-v1](../analytics/financial-model.md). Без внешних подключений, доступа к приватным снимкам и изменения ADR. Только учебный день без внешних движений и явно заданные независимые наблюдения счёта.

## Критерии завершения

- [x] Проверены −1 USD по Balance из комиссии, −332 USD по Equity без проводок, граничное исполнение и разрыв пути.
- [x] Сверены границы и разрыв ряда, переходы к снимкам и независимость от отбора по символу.
- [x] Проверены RU/EN, узкий экран, локальные ссылки и уникальность ID.

## Проверки

| Команда | Условия | Получено |
|---|---|---|
| В `experiments/python` выполнить `python -m unittest test_history_lab test_history_drawdown test_history_open test_history_money test_audit_math test_tickmill_dashboard` | Python 3.14 | 56 из 56 |
| `node --test prototype/tests/*.test.cjs`, `node prototype/scripts/build.cjs --check` | Node.js 26 | 101 из 101, сборка совпала |
| `python experiments/python/history_lab.py` и повторно с `--check` | Сборка учебных примеров | 5 файлов совпали |
| `node prototype/tests/history-day-browser.cjs` и аналогично open, lab, report | Edge без сети, RU/EN, обе темы | 4 из 4 |
| `python experiments/python/document_checks.py`, `git diff --check` | Новые файлы проверены отдельно | Пройдено |

## Передача

- Изменены `prototype/src/analytics/history-tools.js`, `prototype/src/pages/history-drawdown.js`, `prototype/src/styles/history.css`, `prototype/tests/history-tools.test.cjs`, `prototype/tests/history-day-browser.cjs`.
- Задача и результаты, [метод](../analytics/financial-model.md), [прослеживаемость](../specification/20-traceability.md), [MT5 Guide](../research/mt5-guide.md), README [прототипа](../../prototype/README.md) и [опытов](../../experiments/README.md), [статус](../../PROJECT_STATUS.md), [история](../../CHANGELOG.md).

Далее TASK-165 / HISTORY-48. Добавить в локальный каталог контроль двух рыночных входов из TEST-LAT-001. Отделить историю от подтверждённого ответа, показать доступность границ и свежесть чтений пинга на синтетике.
