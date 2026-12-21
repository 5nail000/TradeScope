# TASK-199 · Открытые позиции по владельцу, символу и направлению

Done · Dialog 005 · [HISTORY-82](../research/history-open-directions-results.md) · [TEST-DASH-001](../specification/20-traceability.md#test-dash-001)

## Результат и границы

В разделе открытых позиций показаны прибыль без свопа, накопленный своп и итог по выбору и всему счёту. BUY и SELL одного владельца на одном символе видны отдельно. От суммы группы можно перейти к каждой позиции.

Показан остаток на момент снимка. Учитывается открытый объём после частичных выходов. Объёмы суммируются только внутри одного символа и направления, расчёт в целых единицах 10⁻⁸ лота. Владелец определён по входу. Разбиение не устанавливает версию советника, состав сетки или историческую просадку. Накопленный своп уже включён в итог. Между датами обзора остаток не переносится.

## Критерии завершения и проверки

- [x] Проверены 19 групп, общий итог и фильтры. Пройдены node prototype/tests/history-observer-browser.cjs, node prototype/tests/history-changes-browser.cjs, node prototype/tests/history-session-browser.cjs и node prototype/tests/history-lab-browser.cjs.
- [x] Набор Python из [TASK-182](TASK-182-history-local-store.md) с дополнениями, 81 тестов. Пройдены 116 тестов node --test prototype/tests/*.test.cjs и node prototype/scripts/build.cjs --check.
- [x] python experiments/python/tickmill_dashboard.py и --check, node prototype/tests/history-browser.cjs на локальной демоистории в Edge. Сверены все 326 дат и 1 296 страниц. Отдельно проверена сборка python experiments/python/history_lab.py --check.
- [x] python experiments/python/document_checks.py, git diff --check, контроль новых файлов, ID, ссылок и статусов.

## Передача

Изменены history-tools.js, history.js, history.css, history-tools.test.cjs, history-browser.cjs, prototype/README.md и спецификация 14. Обновлены также TASK, отчёт, mt5-guide, спецификация 20, статус и история изменений. Терминалы не запускались. Далее TASK-200, исключить одновременную запись двух сборщиков в одну локальную историю.
