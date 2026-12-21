# TASK-196 · Сохранение версий без открытого просмотра

Done · Dialog 005 · [HISTORY-79](../research/history-observer-archive-results.md) · [TEST-DASH-001](../specification/20-traceability.md#test-dash-001)

## Результат и границы

Разовое и периодическое чтение v2 сохраняют проверенные версии в локальной SQLite даже при закрытом просмотре. Перед новым чтением сборщик повторяет импорт прежнего JSON. При недоступности хранилища цикл останавливается до следующей замены файла.

Режим рассчитан на один сборщик на каталог. JSON и SQLite записываются последовательно. Между заменой файла и записью базы возможен разрыв, поэтому последний JSON нужен для восстановления. База содержит проекцию каждого принятого снимка, а полный файл MT5 остаётся только для последней выгрузки. Пропущенные между опросами состояния не восстанавливаются. Непрерывный процесс не запущен.

## Критерии завершения и проверки

- [x] Пройдены node prototype/tests/history-observer-browser.cjs и node prototype/tests/history-session-browser.cjs. Проверены хранение при выключенном просмотре, повтор при старте и переход на одиночный сбор после ошибки.
- [x] Набор Python из [TASK-182](TASK-182-history-local-store.md) с дополнениями, 79 тестов. Пройдены 114 тестов node --test prototype/tests/*.test.cjs и node prototype/scripts/build.cjs --check.
- [x] python experiments/python/tickmill_dashboard.py и --check, node prototype/tests/history-browser.cjs на локальной демоистории в Edge. Сверены все 326 дат и 1 296 страниц. Отдельно проверена сборка python experiments/python/history_lab.py --check.
- [x] python experiments/python/document_checks.py, git diff --check, контроль новых файлов, ID, ссылок и статусов.

## Передача

Изменены tickmill_capture.py, test_tickmill_observer.py, README лаборатории и прототипа, ROADMAP.md и спецификация 14. Обновлены также TASK, отчёт, mt5-guide, спецификация 20, статус и история изменений. Терминалы не запускались. Далее TASK-197, проверить готовность данных для анализа исполнения по сохранённым снимкам v2 при их наличии.
