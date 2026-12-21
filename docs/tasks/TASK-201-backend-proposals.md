# TASK-201 · Границы серверных процессов и хранения

Done · Dialog 005 · TASK-201 · [Статус](../../PROJECT_STATUS.md)

## Результат и границы

Подготовлены [ADR-002](../architecture/adr/ADR-002-processing.md) и [ADR-004](../architecture/adr/ADR-004-storage.md) для выбора схемы первого серверного стенда. Предложения оставлены в статусе Proposed. Сверены [ADR-006](../architecture/adr/ADR-006-delivery.md), [условия Dialog 005](../research/dialog-005-gates.md) и [испытание восстановления](../deployment/restore-drill.md). Принятие и миграции в задачу не входят.

## Критерии и проверки

- [x] Указаны полномочия, границы транзакций, повтор после потери ответа, остановка при недоказанной независимой фиксации и откат.
- [x] Для идентификаторов и десятичных величин показана связь с протоколом и словарём. Для обоих решений заданы условия пересмотра и испытания.
- [x] Из experiments/python выполнено python -m unittest test_delivery test_continuity_lab test_flow_lab test_history_projection test_revision_store test_overview_lab test_tickmill_store test_tickmill_observer. Пройдены 67 тестов на локальных моделях. Они не подтверждают свойства развёрнутого сервера.
- [x] python experiments/python/document_checks.py, git diff --check, проверка новых файлов, уникальности номеров и статусов.

## Передача

Добавлены два ADR и этот файл. Обновлены реестр, спецификации 07, 08 и 20, ROADMAP.md, PROJECT_STATUS.md, CHANGELOG.md. MT5, PostgreSQL и VPS не запускались. AUD-007 и AUD-008 открыты. Далее TASK-202, проверить повторную выдачу фонового задания и устаревшую публикацию при исправлении. Если старая попытка способна изменить опубликованный результат, пересмотреть условие публикации до выбора реализации.
