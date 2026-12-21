# TASK-192 · Хранение неизменных ордеров между снимками v2

Done · Dialog 005 · [HISTORY-75](../research/history-shared-timing-results.md) · [TEST-DASH-001](../specification/20-traceability.md#test-dash-001)

## Результат и границы

SQLite сохраняет интервалы исполнения блоками до 256 ордеров. Новой версии достаточно ссылок на неизменные блоки. Старый формат с ордерами в заголовке читается без перезаписи.

Первый снимок стал больше примерно на 246 КБ. При вставке старого ордера могут сместиться последующие блоки. Точный повтор в периодическом сборщике отсекается до записи, здесь его принудительно передали прямо в хранилище. Замер не включает исходный JSON, HTML, временные файлы, очистку и рост от открытых позиций. Опыт не определяет производственную схему.

## Критерии завершения и проверки

- [x] Сверены размеры, идентичность восстановленных снимков и совместимость с прежними заголовками. Пройдены node prototype/tests/history-observer-browser.cjs и node prototype/tests/history-session-browser.cjs.
- [x] Набор Python из [TASK-182](TASK-182-history-local-store.md) с дополнениями, 73 тестов. Пройдены 113 тестов node --test prototype/tests/*.test.cjs и node prototype/scripts/build.cjs --check.
- [x] python experiments/python/tickmill_dashboard.py и --check, node prototype/tests/history-browser.cjs на локальной демоистории в Edge. Сверены все 326 дат и 1 296 страниц. Отдельно проверена сборка python experiments/python/history_lab.py --check.
- [x] python experiments/python/document_checks.py, git diff --check, контроль новых файлов, ID, ссылок и статусов.

## Передача

Изменены tickmill_store.py, test_tickmill_store.py, tickmill_store_size.py и prototype/README.md. Обновлены также TASK, отчёт, mt5-guide, спецификация 20, статус и история изменений. Терминалы не запускались. Далее TASK-193, открыть разделение закрытых позиций по результату и причине выхода на сохранённой истории.
