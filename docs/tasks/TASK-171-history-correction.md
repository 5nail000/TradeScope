# TASK-171 — Сравнение сводок после исправления комиссии

## Результат

Done · [приоритет рабочей версии](../../ROADMAP.md) · [HISTORY-54](../research/history-correction-results.md) · [TEST-DASH-001](../specification/20-traceability.md#test-dash-001). Владелец может перейти между двумя редакциями сводки и раскрыть исправленную комиссию даже при выборе другого инструмента.

## Границы

Только [учебный архив](../research/history-archive-results.md), LAB-UTC и один явно заданный случай. У каждой редакции свои наблюдения счёта. Изменений ADR, подключения MT5, приватных данных и отправки отчётов нет.

## Критерии завершения

- [x] Исправлена только комиссия #13020. Сводки дают +7,50 и +7,25 USD. Контрольные суммы сопоставлены с детализацией обеих версий.
- [x] Старые конечные Balance и Equity отклонены до записи файлов. Старая промежуточная Equity обнаружена при согласованных границах.
- [x] Проверены просмотр обеих редакций на RU/EN, возврат, выбор другого символа и переход к проводке. Доступен исходный журнал версий SET.
- [x] Сверены локальные ссылки, статусы, идентификаторы и новые файлы.

## Проверки

| Команда | Условия и результат |
|---|---|
| Из `experiments/python` выполнить `python -m unittest test_history_archive test_history_lab test_history_open test_archive_lab test_overview_lab test_tickmill_dashboard test_history_projection test_statement_lab` | Python 3.14, 63 из 63 |
| `node --test prototype/tests/*.test.cjs` и `node prototype/scripts/build.cjs --check` | Node.js 26, 104 из 104, основная сборка совпала |
| `python experiments/python/history_lab.py` и повторно с `--check` | Все семь HTML-файлов совпали побайтно |
| `node prototype/tests/history-lab-browser.cjs` и аналогично day, assignments, report, open | Edge без сети, локальный Playwright через NODE_PATH, 5 из 5. Устранено пересечение атрибутов с журналом назначений. В каталоге три сравнения при 360, 768 и 1360 px |
| `python experiments/python/document_checks.py` и `git diff --check` | Пройдены, неотслеживаемые файлы проверены отдельно |

## Передача

- В `experiments/python` изменены `history_open.py`, `history_archive.py`, `history_lab.py`, `test_history_archive.py`, `test_history_lab.py`.
- В `prototype` изменены `src/pages/history.js`, `src/pages/history-lab.html`, `src/styles/history.css`, `tests/history-lab-browser.cjs`.
- Документы — эта задача, [результаты](../research/history-correction-results.md), [MT5 Guide](../research/mt5-guide.md), [прослеживаемость](../specification/20-traceability.md), README [опытов](../../experiments/README.md) и [прототипа](../../prototype/README.md), [статус](../../PROJECT_STATUS.md), [история](../../CHANGELOG.md).

Далее TASK-172 / HISTORY-55. Проверить экспорт обеих редакций в подробный и обобщённый HTML. Сверить суммы по OPEN-BUY, отсутствие идентификаторов архива и неизменность предыдущего файла. Без отправки и внешних подключений.
