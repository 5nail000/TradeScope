# TASK-190 · Переключение аналитики без перерисовки обзора

Done · Dialog 005 · [HISTORY-73](../research/history-comparison-performance-results.md) · [TEST-DASH-001](../specification/20-traceability.md#test-dash-001)

## Результат и границы

Смена разреза, метрики и сортировки в диаграмме обновляет только сравнение. График, раскрытая просадка, страница проводок и текущий список исполнений остаются на месте.

Измерялась работа обработчика на одном компьютере. Время загрузки, ожидание кадра, сеть, брокер и задержка исполнения ордера не входят. Изменение фильтров и общей выборки по-прежнему требует полного пересчёта.

## Критерии завершения и проверки

- [x] Проверить неизменность графика и деталей при смене метрики. Пройдены node prototype/tests/history-session-browser.cjs и node prototype/tests/history-changes-browser.cjs.
- [x] Набор Python из [TASK-182](TASK-182-history-local-store.md) с дополнениями, 68 тестов. Пройдены 113 тестов node --test prototype/tests/*.test.cjs и node prototype/scripts/build.cjs --check.
- [x] python experiments/python/tickmill_dashboard.py и --check, node prototype/tests/history-browser.cjs на локальной демоистории в Edge. Сверены все 326 дат и 1 296 страниц. Отдельно проверена сборка python experiments/python/history_lab.py --check.
- [x] python experiments/python/document_checks.py, git diff --check, контроль новых файлов, ID, ссылок и статусов.

## Передача

Изменены history-tools.js, history.js, history-browser.cjs и prototype/README.md. Обновлены также TASK, отчёт, mt5-guide, спецификация 20, статус и история изменений. Терминалы не запускались. Далее TASK-191, подготовить периодическое чтение демоистории наблюдателем без запуска H в ходе разработки.
