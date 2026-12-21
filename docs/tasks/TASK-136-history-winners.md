# TASK-136 — Риск прибыльных позиций

## Результат

Done · локальная проверка MVP · [HISTORY-19](../research/history-winners-results.md) · [BR-002 и UC-002](../specification/02-business-requirements.md) · [FR-MAE-003/004](../specification/03-functional-requirements.md). На 13 прибыльных закрытиях доступны десять полных денежных путей. Из строки SELL #212 открывается убыток 240 USD при Ask 102,40, итог +12 USD. Три исключения видны с причинами.

## Границы

Для [UC-002](../specification/02-business-requirements.md) дать переход из прибыльных закрытий сразу к первому достижению максимального убытка от входа. Убыток от входа и падение от пика дают разный порядок. Для выпуска достаточно сверить порядок на известных суммах, проверить исключения и точку перехода. Порог опасного риска не задан. Только учебная история. Без торговых вызовов, подключения к MT5, приватной выгрузки и изменений ADR.

## Критерии завершения

- [x] Отобраны прибыльные по чистому итогу за всю жизнь, сверены 10/13 и причины трёх исключений.
- [x] Проверена сортировка по точным суммам, включая равенство после округления. Для нулевого убытка не создаётся время достижения.
- [x] Проверены переход к нужному тику, фильтры, возврат, RU/EN и узкий экран.

## Проверки

| Команда | Условия и цель | Получено |
|---|---|---|
| [Python из TASK-135](TASK-135-history-capture.md) | Python 3.14 и .venv с NumPy, включая порядок до округления | 212 + 10 прошли |
| `node --test prototype/tests/*.test.cjs` и `node prototype/scripts/build.cjs --check` | Из корня, Node.js 26 | 64 из 64, сборка совпала |
| `node prototype/tests/history-money-browser.cjs --preview` и девять сценариев [TASK-133](TASK-133-history-ranges.md) без флага | Edge без сети, Playwright, 1360, 768 и 360 пикселей | 10 из 10 |
| `python experiments/python/document_checks.py` и `git diff --check` | Ссылки, ID, формат, новые файлы проверены отдельно | Пройдено |

## Передача

- В `experiments/python/` — `history_money.py`, `test_history_money.py`.
- В `prototype/` — `src/pages/history-money.js`, `src/pages/history.js`, `src/styles/history.css`, `tests/history-money-browser.cjs`.
- Задача и результаты, [метод](../analytics/mae-mfe.md), [прослеживаемость](../specification/20-traceability.md), [MT5 Guide](../research/mt5-guide.md), README [прототипа](../../prototype/README.md) и [опытов](../../experiments/README.md), [статус](../../PROJECT_STATUS.md), [история](../../CHANGELOG.md).

Далее проверить предварительные MAE/MFE открытой позиции по учебным тикам до согласованной отсечки. Сохранять время последней котировки и причины неполноты, исключить открытые позиции из статистики закрытых.
