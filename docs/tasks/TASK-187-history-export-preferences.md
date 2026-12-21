# TASK-187 · Восстановление рабочего вида Tickmill

Done · Dialog 005 · [HISTORY-70](../research/history-export-preferences-results.md) · [TEST-DASH-001](../specification/20-traceability.md#test-dash-001)

## Результат и границы

Обзор запоминает выбор периода, языка, темы, групп, Magic, символа и разреза сравнения. Для новых связанных снимков имена и группы сохраняются при обновлении того же источника и формата.

Настройки локальны для браузера. Доступность его хранилища на локальных файлах зависит от среды. Старая выгрузка без метки по-прежнему привязана к её содержимому. Если выбор недоступен, обзор требует сброса вместо подмены фильтра. Сброс сохраняет имена и группы.

## Критерии завершения и проверки

- [x] Повторить открытие с сохранённым выбором, заменить выгрузку и вернуться. Пройдены node prototype/tests/history-changes-browser.cjs и node prototype/tests/history-day-browser.cjs.
- [x] Набор Python из [TASK-182](TASK-182-history-local-store.md) с дополнениями, 68 тестов. Пройдены 110 тестов node --test prototype/tests/*.test.cjs и node prototype/scripts/build.cjs --check.
- [x] python experiments/python/tickmill_dashboard.py и --check, node prototype/tests/history-browser.cjs на локальной демоистории в Edge. Сверены все 326 дат и 1 296 страниц. Отдельно проверена сборка python experiments/python/history_lab.py --check.
- [x] python experiments/python/document_checks.py, git diff --check, контроль новых файлов, ID, ссылок и статусов.

## Передача

Изменены tickmill_dashboard.py, history.js, history-groups.js, history-browser.cjs, history-changes-browser.cjs и prototype/README.md. Обновлены также TASK, отчёт, mt5-guide, спецификация 20, статус и история изменений. Терминалы не запускались. Далее TASK-188, обновлять открытый обзор при публикации нового локального снимка.
