# TASK-158 — Издержки по Magic и группам

## Результат

Done · локальная проверка MVP · [HISTORY-41](../research/history-group-costs-results.md) · [FR-DASH-002/003, FR-EXEC-001](../specification/03-functional-requirements.md). Показатель «Издержки» раскрывает комиссии, свопы и сборы по позициям и проводкам. Доступны итог выбора без повторов, объяснение пересечений, переход к позиции на срезе и сохранение выбора.

## Границы

Только синтетическая история v2, метод [posted-usd-v2](../analytics/financial-model.md). Без внешних подключений, доступа к приватным снимкам и изменения ADR. Используются исходные знаки сумм торговых проводок. Отдельные списания без привязки к сделке вне примера.

## Критерии завершения

- [x] Проверены исходные знаки комиссии, свопа, сбора и возврата. Для общих издержек −1,30 USD сумма столбцов −2,25 даёт уникальный итог −0,95.
- [x] Сверены итог без повторов, переход к позиции и восстановление выбора.
- [x] Проверены RU/EN, узкий экран, локальные ссылки и уникальность ID.

## Проверки

| Команда | Условия | Получено |
|---|---|---|
| `node --test prototype/tests/*.test.cjs`, `node prototype/scripts/build.cjs --check` | Node.js 26, повторно после проверки нескольких пар дублей | 97 из 97, сборка совпала |
| `node prototype/tests/history-day-browser.cjs`, аналогично для open, report | Edge без сети, Playwright, RU/EN, 1360, 768 и 360 пикселей | 3 из 3 |
| Python | Учебные модели пересобраны в сценариях Edge, код Python без изменений | Полный набор повторно не запускался |
| `python experiments/python/document_checks.py`, `git diff --check` | Новые файлы проверены отдельно | Пройдено |

## Передача

- Изменены `prototype/src/analytics/history-tools.js`, `prototype/src/pages/history.js`, `prototype/src/styles/history.css`, `prototype/tests/history-tools.test.cjs`, `prototype/tests/history-day-browser.cjs`, `prototype/tests/history-open-browser.cjs`.
- Задача и результаты, [метод](../analytics/financial-model.md), [прослеживаемость](../specification/20-traceability.md), [MT5 Guide](../research/mt5-guide.md), README [прототипа](../../prototype/README.md) и [опытов](../../experiments/README.md), [статус](../../PROJECT_STATUS.md), [история](../../CHANGELOG.md).

Далее TASK-159 / HISTORY-42. Добавить сравнение инструментов по проводкам, вкладу и издержкам. Проверить раскрытие по владельцам, отбор сделок и возврат к группам и периоду.
