# TASK-200 · Один сборщик на локальную историю v2

Done · Dialog 005 · [HISTORY-83](../research/history-collector-lock-results.md) · [TEST-DASH-001](../specification/20-traceability.md#test-dash-001)

## Результат и границы

Разовый и периодический запуск tickmill_capture.py используют одну блокировку каталога. Повторный запуск завершается до запроса учётных данных и обращения к MT5. Процесс просмотра не захватывает блокировку сборщика.

Участвуют процессы этого локального сборщика, использующие один и тот же файл history-v2.lock. Присутствие файла не означает занятость. Защита не распространяется на посторонние программы и распределённое хранение. Проверена ветка Windows. Фактический вход в терминал не выполнялся.

## Критерии завершения и проверки

- [x] Пройдены python -m unittest test_tickmill_observer из experiments/python, node prototype/tests/history-observer-browser.cjs и node prototype/tests/history-session-browser.cjs. Проверены два процесса, аварийное завершение и параллельный просмотр.
- [x] Набор Python из [TASK-182](TASK-182-history-local-store.md) с дополнениями, 83 тестов. Пройдены 116 тестов node --test prototype/tests/*.test.cjs и node prototype/scripts/build.cjs --check.
- [x] python experiments/python/tickmill_dashboard.py и --check, node prototype/tests/history-browser.cjs на локальной демоистории в Edge. Сверены все 326 дат и 1 296 страниц. Отдельно проверена сборка python experiments/python/history_lab.py --check.
- [x] python experiments/python/document_checks.py, git diff --check, контроль новых файлов, ID, ссылок и статусов.

## Передача

Изменены tickmill_capture.py, test_tickmill_observer.py, README лаборатории и прототипа, спецификация 14. Обновлены также TASK, отчёт, mt5-guide, спецификация 20, статус и история изменений. Терминалы не запускались. Далее TASK-201, подготовить предложения ADR-002 и ADR-004 для производственного сервера и хранилища без их утверждения.
