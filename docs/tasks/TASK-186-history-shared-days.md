# TASK-186 · Повторное использование неизменившихся дней

Done · Dialog 005 · [HISTORY-69](../research/history-shared-days-results.md) · [TEST-DASH-001](../specification/20-traceability.md#test-dash-001)

## Результат и границы

SQLite сохраняет новые строки только для изменённых дней. Неизменившиеся даты ссылаются на исходные строки напрямую. Предыдущие срезы, сверка сводки и страницы операций сохранены.

Это локальная оптимизация проводок одного проверенного источника. Сопоставляются полные строки, включая цену и время. Заголовок, открытые позиции и интервалы v2 сохраняются целиком. Чтение полной истории при сверке сохраняется. Объём журнала транзакции, скорость сетевой доставки и эксплуатационная нагрузка не измерялись. Удаление базовых версий без учёта ссылок не допускается.

## Критерии завершения и проверки

- [x] Проверить прямые ссылки на прежние дни, откат и чтение старых страниц. Пройдены python experiments/python/tickmill_store_size.py и node prototype/tests/history-changes-browser.cjs.
- [x] Набор Python из [TASK-182](TASK-182-history-local-store.md) с дополнениями, 68 тестов. Пройдены 110 тестов node --test prototype/tests/*.test.cjs и node prototype/scripts/build.cjs --check.
- [x] python experiments/python/tickmill_dashboard.py и --check, node prototype/tests/history-browser.cjs на локальной демоистории в Edge. Сверены все 326 дат и 1 296 страниц. Отдельно проверена сборка python experiments/python/history_lab.py --check.
- [x] python experiments/python/document_checks.py, git diff --check, контроль новых файлов, ID, ссылок и статусов.

## Передача

Изменены tickmill_store.py, test_tickmill_store.py, оба README экспериментов и прототипа, спецификации 07, 14 и отчёт HISTORY-65. Добавлен tickmill_store_size.py. Обновлены также TASK, отчёт, mt5-guide, спецификация 20, статус и история изменений. Терминалы не запускались. Далее TASK-187, сохранять выбранный вид и группы при обновлении одного источника.
