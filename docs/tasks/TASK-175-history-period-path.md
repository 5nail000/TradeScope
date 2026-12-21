# TASK-175 — MAE и MFE на историческом срезе

## Результат

Done · [приоритет рабочей версии](../../ROADMAP.md) · [HISTORY-58](../research/history-period-path-results.md) · [TEST-MAE-001](../specification/20-traceability.md#test-mae-001). Из исторической описи и проводки доступны экстремумы до отсечки и исходные тики.

## Границы

Сделка с частичным выходом. Часы LAB-UTC и цена постоянного входа. Подтверждение торговых проводок не заменяет покрытие котировок. Только синтетика. Без изменения ADR, MT5, VPS и приватных данных.

## Критерии завершения

- [x] Проверены BUY по Bid, MAE 25, MFE 10 на срезе и MFE 40 за всю жизнь, обе редакции.
- [x] Проверены полночь, равные метки, пропуск, отсутствие источника, неизвестный пункт, переход к тикам и согласованность качества в отчёте.
- [x] Сверены RU/EN, мобильная ширина, документация, локальные ссылки, статусы и новые ID.

## Проверки

| Команда | Условия и результат |
|---|---|
| Из `experiments/python` выполнить `python -m unittest test_history_archive test_history_lab test_history_open test_archive_lab test_overview_lab test_tickmill_dashboard test_history_projection test_statement_lab test_history_excursions` | Python 3.14, 79 из 79 |
| `node --test prototype/tests/*.test.cjs` и `node prototype/scripts/build.cjs --check` | Node.js 26, 107 из 107, сборка совпала |
| `python experiments/python/history_lab.py` и повторно с `--check` | Семь файлов совпали побайтно |
| `node prototype/tests/history-lab-browser.cjs` и аналогично day, open, excursions, report, revision-reports | Edge без сети, Playwright через NODE_PATH, проверки пройдены |
| `python experiments/python/document_checks.py` и `git diff --check` | Пройдены, неотслеживаемые файлы проверены отдельно |

## Передача

Изменены `experiments/python/history_open.py`, `experiments/python/history_archive.py`, `experiments/python/test_history_archive.py`, `prototype/src/pages/history.js`, `prototype/src/pages/history-excursions.js`, `prototype/src/pages/history-quality.js`, `prototype/tests/history-lab-browser.cjs` и [метод](../analytics/mae-mfe.md). Также обновлены эта задача, [результаты](../research/history-period-path-results.md), [прослеживаемость](../specification/20-traceability.md), [MT5 Guide](../research/mt5-guide.md), README [опытов](../../experiments/README.md) и [прототипа](../../prototype/README.md), [статус](../../PROJECT_STATUS.md) и [история](../../CHANGELOG.md).

Далее TASK-176 / HISTORY-59. Рассчитать денежный путь открытой #103 до полуночи. Учесть 0,6 лота после частичного выхода, сверить итог со снимком и показать денежный минимум без будущих тиков. Только синтетика.
