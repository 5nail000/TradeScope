# TASK-146 — Качество данных за период

## Результат

Done · локальная проверка MVP · [HISTORY-29](../research/history-quality-results.md) · [FR-DASH](../specification/03-functional-requirements.md). В обзоре раздельно видны снимки границ, покрытие MAE/MFE и интервалы исполнения. Из причин можно открыть проблемную позицию или исключённые ордера с сохранением фильтров.

## Границы

Для FR-DQ-001–003 и FR-DASH-005 дать владельцу разобраться с недостающими данными из сводки. Проверить разные основания отбора, отсутствие снимка и переход к исходному объекту. Не выводить единый процент для разных методов. Только синтетическая история v2. Без торговых вызовов, подключения к MT5, приватной выгрузки и изменений ADR.

## Критерии завершения

- [x] Сверены 2/2 границ, 3/5 ценовых рядов, 2/5 пар в пунктах и 6/6 рыночных ордеров.
- [x] Числа различают ноль и отсутствие наблюдений. В прошлую дату не перенесены текущие котировки.
- [x] Проверены детализация, выбор по символу и возврат из ордеров на RU/EN, включая 360 пикселей.

## Проверки

| Команда | Условия и цель | Получено |
|---|---|---|
| [Python из TASK-142](TASK-142-history-episode.md) | Python 3.14 и .venv с NumPy | 233 + 10 прошли |
| `node --test prototype/tests/*.test.cjs` и `node prototype/scripts/build.cjs --check` | Из корня, Node.js 26 | 77 из 77, сборка совпала |
| `node prototype/tests/history-open-browser.cjs --preview` и десять сценариев [TASK-136](TASK-136-history-winners.md) без флага | Edge без сети, Playwright, 1360, 768 и 360 пикселей | 11 из 11 |
| `python experiments/python/document_checks.py` и `git diff --check` | Ссылки, ID, формат, новые файлы проверены отдельно | Пройдено |

## Передача

- В `experiments/python/` — `tickmill_dashboard.py`.
- В `prototype/` — `src/analytics/history-tools.js`, `src/analytics/history-orders.js`, `src/pages/history.js`, `src/pages/history-orders.js`, `src/pages/history-quality.js`, `src/styles/history.css`, `tests/history-orders.test.cjs` и `tests/history-open-browser.cjs`.
- Задача и результаты, [метод](../specification/13-data-quality.md), [прослеживаемость](../specification/20-traceability.md), [MT5 Guide](../research/mt5-guide.md), README [прототипа](../../prototype/README.md) и [опытов](../../experiments/README.md), [статус](../../PROJECT_STATUS.md), [история](../../CHANGELOG.md).

Далее TASK-147 / HISTORY-30. Согласовать Balance, Equity и индикатор сверки в шапке с выбранной датой. При отсутствии снимка не подставлять текущий. Добавить прямой вход в дневную сводку на учебном срезе.
