# TASK-188 · Локальный просмотр с автообновлением

Done · Dialog 005 · [HISTORY-71](../research/history-local-viewer-results.md) · [TEST-DASH-001](../specification/20-traceability.md#test-dash-001)

## Результат и границы

Открытый обзор обновляется после успешной публикации выгрузки. При редактировании или просмотре карточки смена версии отложена. Автономный файл остаётся без сетевых запросов.

[Команда запуска](../../experiments/README.md#history-71) читает локальный экспорт. Подключение наблюдателя MT5, удалённая публикация и производственная авторизация отсутствуют. Доступ ограничен локальным процессом и его временным ключом. Вкладка не получает собственный доступ к терминалу. Пока новый файл не поступил, возраст истории увеличивается. Прежний v1 не поддерживает замену на несвязанный снимок.

## Критерии завершения и проверки

- [x] Проверить доступ к снимку и смену версии с открытым окном. Пройдены node prototype/tests/history-session-browser.cjs и node prototype/tests/history-changes-browser.cjs.
- [x] Набор Python из [TASK-182](TASK-182-history-local-store.md) с дополнениями, 68 тестов. Пройдены 110 тестов node --test prototype/tests/*.test.cjs и node prototype/scripts/build.cjs --check.
- [x] python experiments/python/tickmill_dashboard.py и --check, node prototype/tests/history-browser.cjs на локальной демоистории в Edge. Сверены все 326 дат и 1 296 страниц. Отдельно проверена сборка python experiments/python/history_lab.py --check.
- [x] python experiments/python/document_checks.py, git diff --check, контроль новых файлов, ID, ссылок и статусов.

## Передача

Добавлены tickmill_session.py, tickmill-session.html и history-session-browser.cjs. Изменены tickmill_dashboard.py, history.js, README экспериментов и прототипа, спецификации 10 и 16. Обновлены также TASK, отчёт, mt5-guide, спецификация 20, статус и история изменений. Терминалы не запускались. Далее TASK-189, проверить влияние совпадающих времён исполнений на просадку проводок.
