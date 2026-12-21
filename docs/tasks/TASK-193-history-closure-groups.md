# TASK-193 · Причины выхода и чистый итог закрытых позиций

Done · Dialog 005 · [HISTORY-76](../research/history-closure-groups-results.md) · [TEST-DASH-001](../specification/20-traceability.md#test-dash-001)

## Результат и границы

В истории Tickmill доступны группы прибыльных, убыточных и нулевых позиций с фильтром причины последнего выхода. Сумма в списке относится ко всем его страницам. Сверка выше сохраняет все закрытия по исходным фильтрам.

Причина относится к последнему выходу. Отбор по дате закрытия сохраняет все исполнения позиции. В группировке участвует чистая сумма всех торговых проводок, включая комиссии, своп и сбор. Для незакрытых позиций с проводками в периоде итог за жизнь и фильтр финального выхода недоступны. Котировки для MAE/MFE не добавлялись.

## Критерии завершения и проверки

- [x] Проверены все шесть причин закрытия и группы результата на сохранённом v1. Пройдены node prototype/tests/history-excursions-browser.cjs, node prototype/tests/history-lab-browser.cjs, node prototype/tests/history-observer-browser.cjs и node prototype/tests/history-session-browser.cjs.
- [x] Набор Python из [TASK-182](TASK-182-history-local-store.md) с дополнениями, 73 тестов. Пройдены 114 тестов node --test prototype/tests/*.test.cjs и node prototype/scripts/build.cjs --check.
- [x] python experiments/python/tickmill_dashboard.py и --check, node prototype/tests/history-browser.cjs на локальной демоистории в Edge. Сверены все 326 дат и 1 296 страниц. Отдельно проверена сборка python experiments/python/history_lab.py --check.
- [x] python experiments/python/document_checks.py, git diff --check, контроль новых файлов, ID, ссылок и статусов.

## Передача

Изменены tickmill_dashboard.py, analytics/history-excursions.js, pages/history.js, history.css, history-excursions.test.cjs, history-browser.cjs, prototype/README.md и спецификация 14. Обновлены также TASK, отчёт, mt5-guide, спецификация 20, статус и история изменений. Терминалы не запускались. Далее TASK-194, сверить изменение Equity между двумя наблюдениями и отделить движение средств и перенос свопа.
