# TASK-159 — Сравнение инструментов в обзоре

## Результат

Done · локальная проверка MVP · [HISTORY-42](../research/history-symbols-results.md) · [FR-DASH-002/003/005, FR-EXEC-001](../specification/03-functional-requirements.md). Диаграмма по символам показывает проводки, вклад или издержки. Каждый столбец раскрывается по владельцам входа. Из строки владельца доступны операции этого символа с возвратом к раскрытой строке.

## Границы

Только синтетическая история v2, метод [posted-usd-v2](../analytics/financial-model.md). Без внешних подключений, доступа к приватным снимкам и изменения ADR. Используются исходные знаки сумм торговых проводок. Отдельные списания без привязки к сделке вне примера.

## Критерии завершения

- [x] По символу LAB-SELL сумма двух владельцев +119,00 USD. Для Magic 202 проверены две сделки #106 и возврат. Для двух групп сохранён итог −27,50 USD.
- [x] Сверены итог без повторов, переход к позиции и восстановление выбора.
- [x] Проверены RU/EN, узкий экран, локальные ссылки и уникальность ID.

## Проверки

| Команда | Условия | Получено |
|---|---|---|
| `node --test prototype/tests/*.test.cjs`, `node prototype/scripts/build.cjs --check` | Node.js 26 | 98 из 98, сборка совпала |
| `node prototype/tests/history-open-browser.cjs`, аналогично для day, report | Edge без сети, Playwright, RU/EN, 1360, 768 и 360 пикселей | 3 из 3 |
| Python | Синтетические модели пересобраны в Edge. Производственный код не менялся | Полный набор повторно не запускался |
| `python experiments/python/document_checks.py`, `git diff --check` | Новые файлы проверены отдельно | Пройдено |

## Передача

- Изменены `prototype/src/analytics/history-tools.js`, `prototype/src/pages/history.js`, `prototype/src/styles/history.css`, `prototype/tests/history-tools.test.cjs`, `prototype/tests/history-day-browser.cjs`, `prototype/tests/history-open-browser.cjs`, `prototype/tests/order-timing-browser.cjs`.
- Задача и результаты, [метод](../analytics/financial-model.md), [прослеживаемость](../specification/20-traceability.md), [MT5 Guide](../research/mt5-guide.md), README [прототипа](../../prototype/README.md) и [опытов](../../experiments/README.md), [статус](../../PROJECT_STATUS.md), [история](../../CHANGELOG.md).

Далее TASK-160 / HISTORY-43. Показать наблюдаемые просадки Balance и Equity в самой дневной сводке по снимкам выбранного учебного счёта. Сверить границы, пропуски и переход к минимуму. Отдельный LAB-DD не смешивать с дневной историей.
