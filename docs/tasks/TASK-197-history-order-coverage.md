# TASK-197 · Проверка состава ордеров и доступных интервалов

Done · Dialog 005 · [HISTORY-80](../research/history-order-coverage-results.md) · [TEST-DASH-001](../specification/20-traceability.md#test-dash-001)

## Результат и границы

В разделе доступности данных показаны общий счётчик ордеров, число разных ссылок на ордера в исполнениях и разница между ними. Для v2 сверяются отметки регистрации и завершения, первая и последняя сделки и число измеримых интервалов каждого вида. Команда --coverage работает без записи файлов.

Разница со счётчиком v1 не устанавливает причину отсутствия ссылок и не доказывает отмену. Доступность измерений проверена в рамках конкретной выгрузки. Для фактической приёмки v2 нужен сохранённый файл с отдельными строками ордеров. Сравнение между версиями возможно при двух снимках одной подтверждённой привязки. Время клиентского запроса и ответа остаётся неизвестным.

## Критерии завершения и проверки

- [x] Сверены данные v1 с исходными строками. На имитаторе проверен v2. Пройдены node prototype/tests/history-observer-browser.cjs, node prototype/tests/history-changes-browser.cjs и node prototype/tests/history-session-browser.cjs.
- [x] Набор Python из [TASK-182](TASK-182-history-local-store.md) с дополнениями, 81 тестов. Пройдены 114 тестов node --test prototype/tests/*.test.cjs и node prototype/scripts/build.cjs --check.
- [x] python experiments/python/tickmill_dashboard.py и --check, node prototype/tests/history-browser.cjs на локальной демоистории в Edge. Сверены все 326 дат и 1 296 страниц. Отдельно проверена сборка python experiments/python/history_lab.py --check.
- [x] python experiments/python/document_checks.py, git diff --check, контроль новых файлов, ID, ссылок и статусов.

## Передача

Изменены order_timing.py, tickmill_dashboard.py, test_order_timing.py, history.js, history.css, history-browser.cjs, history-observer-browser.cjs, prototype/README.md и спецификация 14. Обновлены также TASK, отчёт, mt5-guide, спецификация 20, статус и история изменений. Терминалы не запускались. Далее TASK-198, сделать доступным поиск по номеру позиции, сделки или ордера во всей выгрузке.
