# TASK-140 — Сверка Balance и Equity за период

## Результат

Done · локальная проверка MVP · [HISTORY-23](../research/history-period-check-results.md) · [FR-DASH](../specification/03-functional-requirements.md). На 2 января Balance изменился на +15 USD, Equity на +7,50 USD. Обе суммы совпали с расчётом. Ненулевое расхождение раскрывается автоматически, при отсутствии снимка сверка помечена как неполная.

## Границы

Для FR-DASH-004 сопоставить движение счёта по двум независимым контрольным снимкам с торговыми проводками, вводом, выводом и переоценкой. Достаточно проверить знак расхождения, отсутствие начального значения и независимость от выбора в обзоре. Только синтетическая история v2. Без торговых вызовов, подключения к MT5, приватной выгрузки и изменений ADR.

## Критерии завершения

- [x] Проверены независимые начальные значения, расчёт изменений и знаки остатков в центах.
- [x] Ввод и вывод отделены от проводок. Фильтр символа не меняет счёт.
- [x] Проверены неполные данные, автоматическое раскрытие расхождения, маркировка синтетики, RU/EN и узкий экран.

## Проверки

| Команда | Условия и цель | Получено |
|---|---|---|
| [Python из TASK-139](TASK-139-history-floating.md) с контролем начального снимка | Python 3.14 и .venv с NumPy | 226 + 10 прошли |
| `node --test prototype/tests/*.test.cjs` и `node prototype/scripts/build.cjs --check` | Из корня, Node.js 26 | 68 из 68, сборка совпала |
| `node prototype/tests/history-open-browser.cjs --preview` и десять сценариев [TASK-136](TASK-136-history-winners.md) без флага | Edge без сети, Playwright, 1360, 768 и 360 пикселей | 11 из 11 |
| `python experiments/python/document_checks.py` и `git diff --check` | Ссылки, ID, формат, новые файлы проверены отдельно | Пройдено |

## Передача

- В `experiments/python/` — `history_open.py` и `test_history_open.py`.
- В `prototype/` — `src/analytics/history-tools.js`, `tests/history-tools.test.cjs`, `src/pages/history.js`, `src/styles/history.css`, `tests/history-open-browser.cjs`.
- Задача и результаты, [метод](../analytics/financial-model.md), [прослеживаемость](../specification/20-traceability.md), [MT5 Guide](../research/mt5-guide.md), README [прототипа](../../prototype/README.md) и [опытов](../../experiments/README.md), [статус](../../PROJECT_STATUS.md), [история](../../CHANGELOG.md).

Далее TASK-141 / HISTORY-24. Проверить наблюдаемую просадку Balance и Equity на учебном пути с вводом и выводом, разрывом ряда и отметками источника. Разделить исходный и очищенный от внешних движений ряды по account-drawdown-v1. Не считать две точки полным путём.
