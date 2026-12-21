# TASK-160 — Наблюдаемая просадка в дневной сводке

## Результат

Done · локальная проверка MVP · [HISTORY-43](../research/history-daily-drawdown-results.md) · [FR-DASH-004/005, FR-DQ-002](../specification/03-functional-requirements.md). В сводке выбранного учебного дня видны Balance и Equity всего счёта. Пик, минимум и наблюдаемый возврат открывают соответствующие снимки. График прерывается на пропуске, полный максимум неизвестен.

## Границы

Только синтетическая история v2, метод [account-drawdown-v1](../analytics/financial-model.md). Без внешних подключений, доступа к приватным снимкам и изменения ADR. Только учебный день без внешних движений и явно заданные независимые наблюдения счёта.

## Критерии завершения

- [x] На девяти снимках подтверждено наблюдаемое снижение Balance 1,00 и Equity 332,00 USD. График разорван, максимум за весь период неизвестен.
- [x] Сверены границы и разрыв ряда, переходы к снимкам и независимость от отбора по символу.
- [x] Проверены RU/EN, узкий экран, локальные ссылки и уникальность ID.

## Проверки

| Команда | Условия | Получено |
|---|---|---|
| В `experiments/python` выполнить `python -m unittest test_history_drawdown test_history_open test_audit_math test_tickmill_dashboard` | Python 3.14 | 41 из 41 |
| `node --test prototype/tests/*.test.cjs`, `node prototype/scripts/build.cjs --check` | Node.js 26 | 98 из 98, сборка совпала |
| `node prototype/tests/history-day-browser.cjs`, аналогично для open, report | Edge без сети, Playwright, RU/EN, 1360, 768 и 360 пикселей | 3 из 3, day повторён с двумя внешними движениями |
| `python experiments/python/document_checks.py`, `git diff --check` | Новые файлы проверены отдельно | Пройдено |

## Передача

- Изменены `experiments/python/history_drawdown.py`, `experiments/python/history_open.py`, `experiments/python/test_history_drawdown.py`, `prototype/src/pages/history-drawdown.js`, `prototype/src/pages/history.js`, `prototype/src/styles/history.css`, `prototype/tests/history-day-browser.cjs`.
- Задача и результаты, [метод](../analytics/financial-model.md), [прослеживаемость](../specification/20-traceability.md), [MT5 Guide](../research/mt5-guide.md), README [прототипа](../../prototype/README.md) и [опытов](../../experiments/README.md), [статус](../../PROJECT_STATUS.md), [история](../../CHANGELOG.md).

Далее TASK-161 / HISTORY-44. Показать в автономной истории оценку от наблюдаемого пересечения уровня Buy Stop и Sell Stop до первого исполнения. Применить существующий метод, отделить ожидание от задержки и проверить пропуски без подключения к MT5.
