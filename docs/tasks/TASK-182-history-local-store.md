# TASK-182 · Сохранение и повторное чтение истории Tickmill

Done · Dialog 005 · [HISTORY-65](../research/history-local-store-results.md) · [TEST-DASH-001](../specification/20-traceability.md#test-dash-001)

## Результат и границы

Владелец может восстановить дашборд из локальной базы или обновить его при замене выгрузки. Зависимости — [HISTORY-64](../research/history-imported-day-results.md), [предлагаемая публикация](../specification/07-backend-architecture.md), [контракт чтения](../specification/10-api.md). Локальная SQLite сохраняет даты MT5. Проекция подтверждённых UTC-страниц не меняется. Производственный контур и решение ADR-004 вне задачи.

## Критерии завершения

- [x] Повторная сборка одного снимка не удваивает строки. Даты и суммы из SQL совпадают с контролем.
- [x] Устаревший или противоречивый снимок не вытесняет текущий. Ошибка при записи страницы оставляет прежний HTML. Восстановление возможно без JSON.
- [x] Проверить чтение с закреплённой версией, новые файлы, документацию и переход к исполнению в Edge.

## Проверки

| Команда | Контроль и результат |
|---|---|
| Из experiments/python, python -m unittest test_tickmill_dashboard test_order_timing test_statement_lab test_history_lab test_history_archive test_tickmill_store test_history_projection test_revision_store | 64 теста пройдены, включая отказ записи, повтор, восстановление, повреждение данных и цикл ожидания |
| Из корня, python experiments/python/tickmill_dashboard.py дважды, затем с --restore и --check | Реальный файл демоистории v1, совпадение всех 1 296 страниц и HTML, один срез |
| node prototype/tests/history-browser.cjs | Восстановленная страница, Edge без сети, пройдено |
| python experiments/python/document_checks.py и git diff --check | Ссылки, ID, статусы и рабочее дерево проверены. Новые файлы проверены отдельно |

## Передача

Изменены tickmill_dashboard.py, добавлены tickmill_store.py и test_tickmill_store.py, обновлены experiments/README.md, спецификации 07, 14 и 20, mt5-guide, отчёт HISTORY-65, статус и история. Локальные SQLite, JSON и HTML в Git не входят. Следующая задача — показывать пользователю давность истории и возможности именно его выгрузки. Возвращаться к живому POC-003 при доступном подключении B.
