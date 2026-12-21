# TASK-194 · Изменение Equity между снимками счёта

Done · Dialog 005 · [HISTORY-77](../research/history-observed-equity-results.md) · [TEST-DASH-001](../specification/20-traceability.md#test-dash-001)

## Результат и границы

Панель изменений показывает разницу Balance и Equity, внешнее движение средств, торговые проводки, переоценку и изменение свопа в остатке. Вклад каждой позиции открывает её полную историю. Итог проверяется в центах по двум согласованным версиям одного источника.

Изменение снимков охватывает весь счёт и может включать поздние добавления из истории. Оно не заменяет оценку на границах периода пользователя. Точное время начисления свопа и распределение по пропущенным суткам из двух состояний не восстанавливаются. В имевшейся выгрузке Tickmill v1 нет привязанной второй версии. На ней дополнительная панель не появляется.

## Критерии завершения и проверки

- [x] Пройдены node prototype/tests/history-changes-browser.cjs, node prototype/tests/history-observer-browser.cjs, node prototype/tests/history-session-browser.cjs и node prototype/tests/history-lab-browser.cjs. Проверены остаток, частичный и последний выход, спорная версия, пополнение и вывод.
- [x] Набор Python из [TASK-182](TASK-182-history-local-store.md) с дополнениями, 75 тестов. Пройдены 114 тестов node --test prototype/tests/*.test.cjs и node prototype/scripts/build.cjs --check.
- [x] python experiments/python/tickmill_dashboard.py и --check, node prototype/tests/history-browser.cjs на локальной демоистории в Edge. Сверены все 326 дат и 1 296 страниц. Отдельно проверена сборка python experiments/python/history_lab.py --check.
- [x] python experiments/python/document_checks.py, git diff --check, контроль новых файлов, ID, ссылок и статусов.

## Передача

Изменены tickmill_store.py, test_tickmill_store.py, pages/history.js, history.css, history-changes-browser.cjs, history-observer-browser.cjs, prototype/README.md и спецификация 14. Обновлены также TASK, отчёт, mt5-guide, спецификация 20, статус и история изменений. Терминалы не запускались. Далее TASK-195, показать задержку обновления при пропаже сигналов сборщика.
