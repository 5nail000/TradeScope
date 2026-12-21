# TASK-145 — Сравнение групп и советников

## Результат

Done · локальная проверка MVP · [HISTORY-28](../research/history-comparison-results.md) · [FR-DASH](../specification/03-functional-requirements.md). В обзоре можно сравнить проводки и вклад по Magic и группам, изменить порядок и раскрыть операции. У двух пересекающихся учебных групп вклады +2,50 и −24,00 USD, итог уникальных позиций −27,50 USD.

## Границы

Для FR-DASH-002/005 связать столбец сравнения с составом и исходными операциями и проверить совпадение итогов с эталоном при пересечении групп. Достаточно сверить поведение при перестановке, фильтрах, ручных входах и неизвестном начале. Только синтетическая история v2. Без торговых вызовов, подключения к MT5, приватной выгрузки и изменений ADR.

## Критерии завершения

- [x] Подтверждён эталон +82, +93 и +85 USD с общими проводками и переносом.
- [x] На диаграмме переключаются показатель, группировка и порядок. При отсутствии оценки показано N/A.
- [x] Проверены редактор групп, раскрытие позиции, возврат, снятие Magic без сброса групп, RU/EN и экран 360 пикселей.

## Проверки

| Команда | Условия и цель | Получено |
|---|---|---|
| [Python из TASK-142](TASK-142-history-episode.md) | Python 3.14 и .venv с NumPy | 233 + 10 прошли |
| `node --test prototype/tests/*.test.cjs` и `node prototype/scripts/build.cjs --check` | Из корня, Node.js 26 | 75 из 75, сборка совпала |
| `node prototype/tests/history-open-browser.cjs --preview` и десять сценариев [TASK-136](TASK-136-history-winners.md) без флага | Edge без сети, Playwright, 1360, 768 и 360 пикселей | 11 из 11 |
| `python experiments/python/document_checks.py` и `git diff --check` | Ссылки, ID, формат, новые файлы проверены отдельно | Пройдено |

## Передача

- В `prototype/` — `src/analytics/history-tools.js`, `tests/history-tools.test.cjs`, `src/pages/history.js`, `src/styles/history.css` и `tests/history-open-browser.cjs`.
- Задача и результаты, [метод](../analytics/financial-model.md), [прослеживаемость](../specification/20-traceability.md), [MT5 Guide](../research/mt5-guide.md), README [прототипа](../../prototype/README.md) и [опытов](../../experiments/README.md), [статус](../../PROJECT_STATUS.md), [история](../../CHANGELOG.md).

Далее TASK-146 / HISTORY-29. Собрать в ежедневном обзоре проверку качества данных за выбранный период с детализацией причин по снимкам, котировкам и ордерам. Не смешивать охват разных объектов и не переносить текущий статус на прошлую дату.
