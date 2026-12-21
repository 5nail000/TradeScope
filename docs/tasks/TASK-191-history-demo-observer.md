# TASK-191 · Периодическое чтение демоистории v2

Done · Dialog 005 · [HISTORY-74](../research/history-demo-observer-results.md) · [TEST-DASH-001](../specification/20-traceability.md#test-dash-001)

## Результат и границы

В tickmill_capture.py добавлен периодический режим с проверкой доступа на каждом цикле. Точный повтор обновляет только сигнал, несогласованный снимок пропускается. Локальная сессия показывает время последней проверки и результат в RU и EN.

Проверен экспериментальный процесс в одной сессии. После потери связи требуется новый запуск. Каждое чтение полное. Между опросами промежуточное состояние может быть пропущено. После аварийного завершения может остаться последний сигнал с его временем. Перенос свопа относится к переходу отчётных суток открытой позиции. Дата выгрузки не устанавливает момент начисления.

## Критерии завершения и проверки

- [x] Пройдены python -m unittest test_tickmill_observer из experiments/python, node prototype/tests/history-observer-browser.cjs и node prototype/tests/history-session-browser.cjs. Проверены обновление без потери выбора и сохранение старого файла при сбое.
- [x] Набор Python из [TASK-182](TASK-182-history-local-store.md) с дополнениями, 71 тестов. Пройдены 113 тестов node --test prototype/tests/*.test.cjs и node prototype/scripts/build.cjs --check.
- [x] python experiments/python/tickmill_dashboard.py и --check, node prototype/tests/history-browser.cjs на локальной демоистории в Edge. Сверены все 326 дат и 1 296 страниц. Отдельно проверена сборка python experiments/python/history_lab.py --check.
- [x] python experiments/python/document_checks.py, git diff --check, контроль новых файлов, ID, ссылок и статусов.

## Передача

Изменены tickmill_capture.py, tickmill_session.py, tickmill-session.html, test_tickmill_observer.py, history-observer-browser.cjs, README лаборатории и прототипа, спецификации 14 и 17. Обновлены также TASK, отчёт, mt5-guide, спецификация 20, статус и история изменений. Терминалы не запускались. Далее TASK-192, проверить и сократить дублирование данных ордеров между версиями v2.
