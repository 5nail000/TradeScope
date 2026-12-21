# TASK-202 · Публикация при исправлении во время расчёта

Done · Dialog 005 · PUB-01 · [Статус](../../PROJECT_STATUS.md)

## Результат и границы

[Локальная модель](../research/publication-results.md) проверяет решение [ADR-002](../architecture/adr/ADR-002-processing.md) для [TEST-DATA-001](../specification/20-traceability.md#test-data-001). Синтетические суммы, временная SQLite, два потока одного процесса. Рабочие узлы не развёртывались. Два предложения ADR не утверждены.

## Критерии и проверки

- [x] Приём исправления завершается, пока расчёт прошлой версии приостановлен. Ни прежнее поколение, ни просроченная попытка того же поколения не публикуют результат.
- [x] Проверены сохранность старого среза, откат до смены указателя, потеря ответа, повтор сообщения, разные счета, конфликт и неизвестная сумма.
- [x] Из experiments/python выполнено python -m unittest test_delivery test_continuity_lab test_flow_lab test_history_projection test_revision_store test_overview_lab test_tickmill_store test_tickmill_observer test_publication_lab test_protocol_lab. Пройдены 83 теста.
- [x] python experiments/python/document_checks.py, git diff --check, проверка изменённых и новых файлов, номеров и статусов.

## Передача

Добавлены publication_lab.py, test_publication_lab.py, этот файл и отчёт PUB-01. Обновлены README лаборатории, MT5 Guide, ADR-002, спецификации 07 и 20, PROJECT_STATUS.md, CHANGELOG.md. Следующий шаг TASK-203, проверка диапазона идентификаторов на пути от импорта до карточки. Для эксплуатационного допуска остаются испытания на целевом стенде.
