# TASK-185 · Проводки и издержки по символам, Magic и группам

Done · Dialog 005 · [HISTORY-68](../research/history-imported-costs-results.md) · [TEST-DASH-001](../specification/20-traceability.md#test-dash-001)

## Результат и границы

В обзоре Tickmill доступны суммы проводок и издержек по символам, Magic и группам. Из каждой строки можно перейти к позиции и точному исполнению. Общая сумма исключает повторы между группами.

В [денежной модели](../analytics/financial-model.md) издержки включают комиссию, проведённый своп и сбор с исходными знаками. Их не вычитают из чистого итога повторно. Своп, начисленный при переносе, не распределяется по датам без истории начислений. Вклад с переоценкой недоступен без двух граничных оценок. При раскрытии выдаются 25 позиций за раз, суммы учитывают всю выборку.

## Критерии завершения и проверки

- [x] Сравнить исходные комиссии, свопы и сборы по символам и Magic, проверить пересечение групп. Дополнительно пройдены node prototype/tests/history-changes-browser.cjs и node prototype/tests/history-lab-browser.cjs.
- [x] Набор Python из [TASK-182](TASK-182-history-local-store.md) с дополнениями, 67 тестов. Пройдены 110 тестов node --test prototype/tests/*.test.cjs и node prototype/scripts/build.cjs --check.
- [x] python experiments/python/tickmill_dashboard.py и --check, node prototype/tests/history-browser.cjs на локальной демоистории в Edge. Сверены все 326 дат и 1 296 страниц. Отдельно проверена сборка python experiments/python/history_lab.py --check.
- [x] python experiments/python/document_checks.py, git diff --check, контроль новых файлов, ID, ссылок и статусов.

## Передача

Изменены prototype/src/pages/history.js, prototype/tests/history-browser.cjs и prototype/README.md. Обновлены также TASK, отчёт, mt5-guide, спецификация 20, статус и история изменений. Терминалы не запускались. Далее TASK-186, сократить дублирование одинаковых дней между выгрузками в локальной БД.
