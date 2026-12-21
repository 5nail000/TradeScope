# TASK-198 · Поиск по номеру MT5 во всей выгрузке

Done · Dialog 005 · [HISTORY-81](../research/history-ticket-lookup-results.md) · [TEST-DASH-001](../specification/20-traceability.md#test-dash-001)

## Результат и границы

Из любого раздела локального дашборда можно найти позицию, сделку или ордер по номеру. Поиск охватывает весь снимок и оставляет выбранные даты и фильтры на месте. Совпадения разных типов показываются отдельными строками.

Точное совпадение по строковому номеру, допускается префикс #. В v1 ордер ищется по ссылке исполнения, переход открывает первую связанную сделку в позиции. В v2 доступен переход к блоку ордера, для ордера без исполнений видны его статус и время регистрации, если оно указано. Поиск ограничен отображаемой версией и торговыми операциями. Запрос не сохраняется в настройках браузера.

## Критерии завершения и проверки

- [x] Пройдены node prototype/tests/history-observer-browser.cjs, node prototype/tests/history-changes-browser.cjs, node prototype/tests/history-session-browser.cjs и node prototype/tests/history-lab-browser.cjs. Проверены результаты по разным типам, строки без исполнений и номера без округления.
- [x] Набор Python из [TASK-182](TASK-182-history-local-store.md) с дополнениями, 81 тестов. Пройдены 115 тестов node --test prototype/tests/*.test.cjs и node prototype/scripts/build.cjs --check.
- [x] python experiments/python/tickmill_dashboard.py и --check, node prototype/tests/history-browser.cjs на локальной демоистории в Edge. Сверены все 326 дат и 1 296 страниц. Отдельно проверена сборка python experiments/python/history_lab.py --check.
- [x] python experiments/python/document_checks.py, git diff --check, контроль новых файлов, ID, ссылок и статусов.

## Передача

Изменены tickmill_dashboard.py, analytics/history-orders.js, pages/history-orders.js, pages/history.js, history.css, history-orders.test.cjs, history-browser.cjs, history-observer-browser.cjs и prototype/README.md. Добавлен pages/history-lookup.js. Обновлены также TASK, отчёт, mt5-guide, спецификация 20, статус и история изменений. Терминалы не запускались. Далее TASK-199, разделить открытые остатки по владельцу входа, символу и направлению со сверкой Equity.
