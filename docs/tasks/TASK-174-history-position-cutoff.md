# TASK-174 — Позиция на конец выбранного периода

## Результат

Done · [приоритет рабочей версии](../../ROADMAP.md) · [HISTORY-57](../research/history-position-cutoff-results.md) · [TEST-POS-001](../specification/20-traceability.md#test-pos-001). FR-DASH-005 и FR-POS-001/002. Из проводки можно открыть состояние позиции на выбранную дату и отдельно всю историю.

## Границы

Архив учебного счёта, один вход и частичные выходы. Опись на конец дня проверяется независимо от окончательного выхода. Только синтетика. Без изменения ADR, MT5, VPS и приватных данных.

## Критерии завершения

- [x] Две сделки до полуночи, остаток 0,6 лота и итог +10 USD. После окончательного выхода +16 USD.
- [x] Проверены отсутствие оценки, ноль, противоречие объёмов, граница в полночь и возврат к проводке.
- [x] Сверены RU/EN, мобильная ширина, документация, локальные ссылки, статусы и новые ID.

## Проверки

| Команда | Условия и результат |
|---|---|
| Из `experiments/python` выполнить `python -m unittest test_history_archive test_history_lab test_history_open test_archive_lab test_overview_lab test_tickmill_dashboard test_history_projection test_statement_lab` | Python 3.14, 66 из 66 |
| `node --test prototype/tests/*.test.cjs` и `node prototype/scripts/build.cjs --check` | Node.js 26, 107 из 107, сборка совпала |
| `python experiments/python/history_lab.py` и повторно с `--check` | Семь файлов совпали побайтно |
| `node prototype/tests/history-lab-browser.cjs` и аналогично day, assignments, revision-reports | Edge без сети, Playwright через NODE_PATH, проверки пройдены |
| `python experiments/python/document_checks.py` и `git diff --check` | Пройдены, неотслеживаемые файлы проверены отдельно |

## Передача

Изменены `experiments/python/history_open.py`, `experiments/python/history_archive.py`, `prototype/src/analytics/history-tools.js`, `prototype/src/pages/history.js`, `prototype/src/styles/history.css`, `prototype/tests/history-tools.test.cjs`, `prototype/tests/history-lab-browser.cjs` и [метод](../analytics/position-lifecycle.md). Также обновлены эта задача, [результаты](../research/history-position-cutoff-results.md), [прослеживаемость](../specification/20-traceability.md), [MT5 Guide](../research/mt5-guide.md), README [опытов](../../experiments/README.md) и [прототипа](../../prototype/README.md), [статус](../../PROJECT_STATUS.md) и [история](../../CHANGELOG.md).

Далее TASK-175 / HISTORY-58. Показать MAE и MFE открытой позиции на историческом срезе до полуночи. У #103 не включать более выгодный Bid 2 января. Проверить пропуск, неизвестный пункт и переход к тику. Только синтетика.
