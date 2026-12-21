# TASK-209 · Приём и расчёт в отдельных процессах

Done · Dialog 005 · PUB-02 · [Статус](../../PROJECT_STATUS.md) · [Результат](../research/publication-process-results.md)

## Результат

Разработчик может повторить сравнение нагрузки для [ADR-002](../architecture/adr/ADR-002-processing.md) с контролем времени чтения и отказа устаревшему процессу. Связь с [TEST-DATA-001](../specification/20-traceability.md#test-data-001).

## Границы

Локальная модель DATA-01, два режима временной SQLite. Нагрузка и часы владения синтетические. Приём и фоновое задание выполняются в разных процессах. На рабочем компьютере доступный PostgreSQL, клиент и локальная среда контейнеров для испытания не обнаружены. Приложение и БД не развёртывались.

## Критерии завершения

- [x] Сравнены одинаковые пакеты при независимом приёме и при полном пересчёте в отдельном процессе.
- [x] Зафиксированы P95, очередь, задержка последнего ответа и подтверждения за время чтения и вычисления.
- [x] Проверены повтор пакета, аварийное завершение, повторная выдача и отказ старой попытке.
- [x] Проверены состав опубликованных строк, общая сумма, прежний результат, документация и Git.

## Проверки

| Команда | Получено |
|---|---|
| python experiments/python/publication_process.py | Две пары серий с 80 пакетами, в каждом случае 28 411 строк и 1 137 страниц |
| Из experiments/python запущен python -m unittest test_tickmill_dashboard test_order_timing test_statement_lab test_history_lab test_history_archive test_tickmill_store test_history_projection test_revision_store test_tickmill_observer test_protocol_lab test_publication_lab test_delivery test_continuity_lab test_flow_lab test_overview_lab | Windows, 151 тестов |
| python experiments/python/document_checks.py, git status --short --branch, git diff --check, проверка новых файлов | Ссылки, идентификаторы, пробелы, отсутствие пароля |

## Передача

Добавлены experiments/python/publication_process.py, задача и отчёт. Обновлены test_publication_lab.py, README лаборатории, ADR-002, спецификации 07 и 20, MT5 Guide, PROJECT_STATUS.md, ROADMAP.md, CHANGELOG.md. Для проверки потери узла и отзыва доступа нужен целевой стенд. Ближайшее независимое применение — контроль исходных значений денежного импорта до приведения к типам хранилища по [ADR-004](../architecture/adr/ADR-004-storage.md).
