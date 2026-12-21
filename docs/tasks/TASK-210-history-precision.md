# TASK-210 · Контроль точности до записи в хранилище

Done · Dialog 005 · HISTORY-90 · [Статус](../../PROJECT_STATUS.md) · [Результат](../research/history-precision-results.md)

## Результат

[Локальная команда](../../experiments/README.md#history-90) позволяет отделить несовместимые с предполагаемым типом исходные числа от расхождений денежных итогов. Применимы [ADR-004](../architecture/adr/ADR-004-storage.md), [протокол](../specification/09-event-protocol.md) и [профиль импорта](../specification/14-historical-import.md).

## Границы

Раздельное чтение локальных v1 и v2 без записи. Вывод содержит только агрегаты. Изменение формата, округление для миграции, подключение к MT5 и производственный сервер вне проверки.

## Критерии завершения

- [x] Сопоставлены точный разбор JSON, действующая проекция, опубликованный срез и независимые суммы по дням.
- [x] Выявлены доли цента и несовместимые объёмы. В строгом режиме есть отдельный код возврата.
- [x] На синтетике проверены границы объёма, конфликт формата, повтор, потеря разрядов, субцентовый сбор, несовпадение с архивом и отсутствие записи.
- [x] Обновлены документы, проверены ID, ссылки и Git.

## Проверки

| Команда | Получено |
|---|---|
| python experiments/python/tickmill_precision.py --require-exact | v2, сверка успешна, код 2 из-за дополнительной точности источника |
| python experiments/python/tickmill_precision.py --v1 | v1, сверка успешна, requiresReview включён |
| Из experiments/python запущен python -m unittest test_tickmill_precision test_tickmill_dashboard test_order_timing test_statement_lab test_history_lab test_history_archive test_tickmill_store test_history_projection test_revision_store test_tickmill_observer test_protocol_lab test_publication_lab test_delivery test_continuity_lab test_flow_lab test_overview_lab | Windows, 156 тестов |
| python experiments/python/document_checks.py, git status --short --branch, git diff --check и проверка новых файлов | Ссылки, номера, пробелы, исключение пароля |

## Передача

В experiments добавлены python/tickmill_precision.py и python/test_tickmill_precision.py, обновлён README. Обновлены задача, отчёт, MT5 Guide, спецификации 09 и 14, проект ADR-004, PROJECT_STATUS.md, ROADMAP.md, CHANGELOG.md. Следующий шаг — контроль обратного чтения чисел и проверка доступности версии спецификации на дату исполнения до принятия правила преобразования.
