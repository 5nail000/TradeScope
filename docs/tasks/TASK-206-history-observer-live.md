# TASK-206 · Проверка поступления сделки через наблюдателя

Done · Dialog 005 · HISTORY-87 · [Статус](../../PROJECT_STATUS.md) · [Результат](../research/history-observer-live-results.md)

## Результат и границы

Владелец может [запустить три цикла](../../experiments/README.md#history-87) и найти исполнение после двух следующих переоценок. В рамках [профиля 14](../specification/14-historical-import.md) использована существующая локальная SQLite. Владелец разрешил локальное хранение тестового инвесторского доступа без публикации в Git. Данные доступа не включаются в аналитическую модель. Производственная обработка, торговый контур, рабочий VPS и решения по [ADR-004](../architecture/adr/ADR-004-storage.md) не изменены.

## Критерии завершения

- [x] Подтверждено локальное чтение защищённой записи, отказ при другой привязке и отсутствие пароля в Git и аналитических файлах.
- [x] В трёх новых версиях проверены остатки, добавленный вход, ссылки на ордер и позицию, изменения Equity и сигнал остановки. Добавление видно и после двух последующих обновлений.
- [x] Проверены повтор, обрыв, несогласованная последняя попытка, удержание исправления, отсутствие двойного свопа в учебном сценарии.
- [x] Обновлены применимые требования, инструкция и передача. Проверены документация и новые файлы.

## Проверки

| Команда | Результат |
|---|---|
| Из experiments/python запущен python -m unittest test_tickmill_dashboard test_order_timing test_statement_lab test_history_lab test_history_archive test_tickmill_store test_history_projection test_revision_store test_tickmill_observer test_protocol_lab test_publication_lab test_delivery test_continuity_lab test_flow_lab test_overview_lab | 142 теста, Windows, Python 3.14 |
| node --test prototype/tests/*.test.cjs, node prototype/scripts/build.cjs --check, python experiments/python/history_lab.py и --check | 117 тестов, сборки проверены |
| experiments/observe-tickmill.cmd | В сессии владельца три успешных цикла с паузой 20 с, в среде разработки перед этим был тайм-аут |
| python experiments/python/tickmill_dashboard.py --orders --recent 3, --orders --coverage, --orders, --orders --check | Три сравнения, 28 332 исполнения, HTML и SQLite согласованы. Для v1 выполнены сборка и --check |
| Из prototype/tests запущены через node history-observer-browser.cjs, history-v2-browser.cjs с --fixture и без него, history-pair-session.cjs, history-browser.cjs, history-changes-browser.cjs | Пройдены сценарии Edge с настоящими и отдельно с учебными данными |
| python experiments/python/document_checks.py, git status --short --branch, git diff --check, проверка неотслеживаемых файлов | Локальные ссылки, уникальность ID, пробелы и исключение приватных данных |

## Передача

Файлы в experiments — capture-tickmill.cmd, observe-tickmill.cmd, README.md и в python — tickmill_secret.py, tickmill_capture.py, tickmill_dashboard.py, test_tickmill_observer.py. В prototype — README.md, src/pages/history.js, src/styles/history.css, tests/history-observer-browser.cjs, tests/history-v2-browser.cjs и tests/history-changes-browser.cjs. Добавлены задача и отчёт. Обновлены MT5 Guide, спецификация 14, PROJECT_CONTEXT.md, PROJECT_STATUS.md, ROADMAP.md и CHANGELOG.md. Следующий шаг — проверить длительное наблюдение и восстановление после разрыва с сохранением проверенного среза. Постоянная служба не устанавливалась.
