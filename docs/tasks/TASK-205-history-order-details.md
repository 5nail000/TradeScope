# TASK-205 · Короткие интервалы и статусы ордеров

Done · Dialog 005 · HISTORY-86 · [Статус](../../PROJECT_STATUS.md) · [Контроль](../research/history-order-details-results.md)

## Результат и границы

После [TASK-204](TASK-204-history-pair.md) владелец может разбирать диапазон 0–49 мс и смотреть строки ордеров без исполнения по статусам MT5. Использованы существующие [поля импорта](../specification/14-historical-import.md) без изменения схемы. Действия в терминале не требуются. Измерения не дают времени ответа клиента или основания для сигналов.

## Критерии и проверки

- [x] Четыре поддиапазона дают исходное число, не пересекаются, не включают N/A или 50 мс. Проверены границы и сохранение общей шкалы.
- [x] Из статуса раскрываются ордера без связанных исполнений, включая строки без даты. Вывод по 25 строк. Статистика v1 не дополнена данными v2.
- [x] Из корня выполнены node --test prototype/tests/*.test.cjs (117), node prototype/scripts/build.cjs --check, python experiments/python/history_lab.py и --check. 137 тестов Python из [TASK-204](TASK-204-history-pair.md) прошли.
- [x] Для обоих профилей выполнены сборка tickmill_dashboard.py и --check. В Edge выполнен node prototype/tests/history-v2-browser.cjs с --fixture и без него. Проверены RU и EN, ширина 360 пикселей, первая и вторая страницы статусов и возврат к первой. Дополнительно пройдены history-orders-browser.cjs, history-observer-browser.cjs и history-session-browser.cjs.
- [x] node prototype/tests/history-pair-session.cjs воспроизвёл две версии из SQLite через локальный просмотрщик. Проверены отложенное обновление, сохранность карточки и выбранного дня. Проверки history-browser.cjs на v1 и history-changes-browser.cjs на учебных изменениях также пройдены.
- [x] Проверены документация, новые файлы и рабочее дерево.

## Передача

Изменены prototype/src/analytics/history-orders.js, prototype/src/pages/history-orders.js, history-lookup.js и history.js, prototype/src/styles/history.css, prototype/tests/history-orders.test.cjs и history-v2-browser.cjs. Обновлены README прототипа, спецификация 14, MT5 Guide, дорожная карта, статус и история. Добавлены задача, отчёт и prototype/tests/history-pair-session.cjs. Дальше проверить поступление новых проводок и остатков при обновлении из наблюдателя. Не сбрасывать выбранный день или открытую карточку при публикации.
