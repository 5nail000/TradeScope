# TASK-139 — Плавающий результат за период

## Результат

Done · локальная проверка MVP · [HISTORY-22](../research/history-floating-results.md) · [FR-DASH](../specification/03-functional-requirements.md). На 2 января проведено +15 USD. Плавающий итог изменился с +6 до −1,50 USD, изменение −7,50 USD. Показаны счёт и выбор, при отсутствии начального среза изменение недоступно.

## Границы

Для FR-DASH-003 проверить раздельный показ проводок, двух срезов и изменения за период. Достаточно сверить переход через полночь, фильтры, предыдущий день и отсутствие начальной точки. Только синтетическая история v2. Без торговых вызовов, подключения к MT5, приватной выгрузки и изменений ADR.

## Критерии завершения

- [x] Разделены проводки, обе граничные оценки и изменение в целых центах.
- [x] Сверены перенос остатка, предыдущий день, выбор по символу и пересекающиеся группы.
- [x] Проверены RU/EN, отсутствие вымышленных нулей, ширина 360 пикселей.

## Проверки

| Команда | Условия и цель | Получено |
|---|---|---|
| [Python из TASK-138](TASK-138-history-reconcile.md) | Python 3.14 и .venv с NumPy | 226 + 10 прошли |
| `node --test prototype/tests/*.test.cjs` и `node prototype/scripts/build.cjs --check` | Из корня, Node.js 26 | 66 из 66, сборка совпала |
| `node prototype/tests/history-open-browser.cjs --preview` и десять сценариев [TASK-136](TASK-136-history-winners.md) без флага | Edge без сети, Playwright, 1360, 768 и 360 пикселей | 11 из 11 |
| `python experiments/python/document_checks.py` и `git diff --check` | Ссылки, ID, формат, новые файлы проверены отдельно | Пройдено |

## Передача

- В `experiments/python/` — `history_open.py` и `test_history_open.py`.
- В `prototype/` — `src/analytics/history-tools.js`, `tests/history-tools.test.cjs`, `src/pages/history.js`, `src/styles/history.css`, `tests/history-open-browser.cjs`.
- Задача и результаты, [метод](../analytics/financial-model.md), [прослеживаемость](../specification/20-traceability.md), [MT5 Guide](../research/mt5-guide.md), README [прототипа](../../prototype/README.md) и [опытов](../../experiments/README.md), [статус](../../PROJECT_STATUS.md), [история](../../CHANGELOG.md).

Далее сверить изменение Balance и Equity за период с проводками, движением средств и изменением плавающего результата по всему счёту. Сохранить недоступность при отсутствии границы.
