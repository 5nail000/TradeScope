# TASK-143 — Открытый риск в обзоре

## Результат

Done · локальная проверка MVP · [HISTORY-26](../research/history-open-risk-results.md) · [FR-DASH](../specification/03-functional-requirements.md). В обзоре две убыточные позиции из пяти дают −36,50 USD со свопом, итог всех пяти −1,50 USD. Указаны расхождения и возраст тиков. Из строки доступна карточка, из списка открытых позиций можно вернуться к прежнему выбору.

## Границы

Для FR-DASH-004/005 и FR-DQ-003 показать потери по открытым позициям до взаимозачёта. Проверить состав, независимость сверки от учётной суммы и границу между историческим и текущим снимками. Только синтетическая история v2. Без торговых вызовов, подключения к MT5, приватной выгрузки и изменений ADR.

## Критерии завершения

- [x] Подтверждены состав убыточных, общий плавающий итог и три статуса сверки.
- [x] Неизвестный возраст отличается от нулевого, историческая дата не подменяется текущей.
- [x] Проверены прямой переход к #305, возврат к выбору OPEN-BUY после открытия #302, RU/EN и узкий экран.

## Проверки

| Команда | Условия и цель | Получено |
|---|---|---|
| [Python из TASK-142](TASK-142-history-episode.md) | Python 3.14 и .venv с NumPy | 233 + 10 прошли |
| `node --test prototype/tests/*.test.cjs` и `node prototype/scripts/build.cjs --check` | Из корня, Node.js 26 | 70 из 70, сборка совпала |
| `node prototype/tests/history-open-browser.cjs --preview` и десять сценариев [TASK-136](TASK-136-history-winners.md) без флага | Edge без сети, Playwright, 1360, 768 и 360 пикселей | 11 из 11 |
| `python experiments/python/document_checks.py` и `git diff --check` | Ссылки, ID, формат, новые файлы проверены отдельно | Пройдено |

## Передача

- В `prototype/` — `src/analytics/history-tools.js`, `tests/history-tools.test.cjs`, `src/pages/history-excursions.js`, `src/pages/history.js`, `src/styles/history.css` и `tests/history-open-browser.cjs`.
- Задача и результаты, [метод](../analytics/financial-model.md), [прослеживаемость](../specification/20-traceability.md), [MT5 Guide](../research/mt5-guide.md), README [прототипа](../../prototype/README.md) и [опытов](../../experiments/README.md), [статус](../../PROJECT_STATUS.md), [история](../../CHANGELOG.md).

Далее TASK-144 / HISTORY-27. В обзоре связать совокупный вклад от торговли с проводками и изменением переоценки по каждой позиции. Проверить перенос остатка, внешние движения и неполную границу.
