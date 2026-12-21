# TASK-203 · Номера MT5 без округления и дубликатов

Done · Dialog 005 · HISTORY-84 · [Статус](../../PROJECT_STATUS.md)

## Результат и границы

[Контроль HISTORY-84](../research/history-identifiers-results.md) проверяет [TEST-DATA-001](../specification/20-traceability.md#test-data-001) и часть требований [ADR-004](../architecture/adr/ADR-004-storage.md) к точности номера. Ошибка воспроизведена на синтетике, в сохранённой истории Tickmill её нет. Производственная БД и драйвер не испытывались.

## Критерии и проверки

- [x] Два соседних 20-значных номера различаются после восстановления и при поиске. Ведущий нуль и переполнение отвергаются. Отказ импорта не изменяет уже проверенную страницу.
- [x] Из experiments/python выполнено python -m unittest test_tickmill_dashboard test_order_timing test_statement_lab test_history_lab test_history_archive test_tickmill_store test_history_projection test_revision_store test_tickmill_observer test_protocol_lab test_publication_lab test_delivery test_continuity_lab test_flow_lab test_overview_lab. Пройдены 129 тестов.
- [x] Из корня выполнены node --test prototype/tests/*.test.cjs, node prototype/scripts/build.cjs --check, python experiments/python/history_lab.py и --check. Пройдены 116 тестов Node и проверки сборок.
- [x] python experiments/python/tickmill_dashboard.py и режимы --coverage и --check, 326 дат и 1 296 страниц. Пройдены node prototype/tests/history-browser.cjs, history-changes-browser.cjs, history-observer-browser.cjs и history-session-browser.cjs из того же каталога. Сохранённый v1 проверен без сети, v2 на имитаторе.
- [x] python experiments/python/document_checks.py, git status --short, git diff --check, контроль новых файлов, ID и ссылок.

## Передача

Изменены order_timing.py, tickmill_dashboard.py, test_tickmill_store.py, history-orders.js, history-lookup.js, history-orders.test.cjs, history-browser.cjs, history-changes-browser.cjs, prototype/README.md, ADR-004, спецификации 14 и 20, MT5 Guide, статус и история изменений. Добавлены задача и отчёт. Следующая фактическая приёмка TASK-204 требует файла history-v2.json в локальном профиле. До его появления не подставлять учебные ордера к v1. Терминалы не запускались.
