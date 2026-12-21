# TASK-195 · Контроль давности сигнала наблюдателя

Done · Dialog 005 · [HISTORY-78](../research/history-observer-age-results.md) · [TEST-DASH-001](../specification/20-traceability.md#test-dash-001)

## Результат и границы

В режиме --orders локальный просмотр сообщает об истечении интервала ожидания, отдельно показывает остановку и некорректное время из будущего. При поступлении следующего сигнала предупреждение снимается без перезагрузки снимка.

Проверка использует часы компьютера. Интервал задаёт паузу между окончанием чтения и началом следующего. Поступление результата может занять дополнительное время. Автоматического вывода о пропаже соединения или отсутствии торгов нет. Сигналы без привязки к отображаемому экспорту не используются.

## Критерии завершения и проверки

- [x] Пройдены node prototype/tests/history-observer-browser.cjs и node prototype/tests/history-session-browser.cjs. Проверены обновление без смены снимка и восстановление после задержки.
- [x] Набор Python из [TASK-182](TASK-182-history-local-store.md) с дополнениями, 76 тестов. Пройдены 114 тестов node --test prototype/tests/*.test.cjs и node prototype/scripts/build.cjs --check.
- [x] python experiments/python/tickmill_dashboard.py и --check, node prototype/tests/history-browser.cjs на локальной демоистории в Edge. Сверены все 326 дат и 1 296 страниц. Отдельно проверена сборка python experiments/python/history_lab.py --check.
- [x] python experiments/python/document_checks.py, git diff --check, контроль новых файлов, ID, ссылок и статусов.

## Передача

Изменены tickmill_session.py, tickmill-session.html, test_tickmill_observer.py, history-observer-browser.cjs, prototype/README.md и спецификация 17. Обновлены также TASK, отчёт, mt5-guide, спецификация 20, статус и история изменений. Терминалы не запускались. Далее TASK-196, сохранять согласованные снимки при выключенном просмотре.
