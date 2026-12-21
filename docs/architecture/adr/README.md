# Реестр архитектурных решений

[Начало](../../../README.md) · [Шаблон ADR](ADR-000-template.md) · [Архитектурный обзор](../../research/initial-architecture-review.md) · [Реестр PoC](../../research/technical-experiments.md)

Ниже зарезервированы номера и темы. Принят ADR-022. Темы ADR-001–ADR-021 открыты. Согласованные принципы продукта уже действуют и приведены в [контексте](../../../PROJECT_CONTEXT.md).

1. Создать запись по шаблону и превратить название темы в ссылку. Добавить статус и дату рядом с названием.
2. Использовать `Proposed` для подготовленного предложения, `Accepted` для согласованного решения и `Rejected` для отклонённого. Отсутствие результата PoC не означает успех.
3. При пересмотре принятого решения оформить новый ADR. Старый получает `Superseded` и ссылку на замену. Сохранить исходное обоснование и историю.

| Резерв ID | Что нужно решить | Основание для выбора |
|---|---|---|
| ADR-001 | Как гарантировать режим наблюдения | Проверка вызовов, зависимостей и отсутствия команд управления |
| ADR-002 | [Разделение приёма, пересчёта и чтения](ADR-002-processing.md) · Proposed 21.12.2026 | Независимый приём данных во время перерасчёта |
| ADR-003 | [Распределение ролей между терминалами](ADR-003-observers.md) · Proposed 19.12.2026 | [POC-001](../../research/technical-experiments.md#poc-001), [POC-002](../../research/technical-experiments.md#poc-002), [POC-004](../../research/technical-experiments.md#poc-004), [POC-016](../../research/technical-experiments.md#poc-016) |
| ADR-004 | [Хранилище наблюдений и точность чисел](ADR-004-storage.md) · Proposed 21.12.2026 | Транзакции, ограничения, расчёт объёма, независимая фиксация |
| ADR-005 | Наблюдения, согласованные операции и исправления | Повторный расчёт после отмены сделки |
| ADR-006 | [Доставка, подтверждение и восстановление](ADR-006-delivery.md) · Proposed 19.12.2026 | [POC-004](../../research/technical-experiments.md#poc-004), [POC-005](../../research/technical-experiments.md#poc-005), [POC-006](../../research/technical-experiments.md#poc-006) |
| ADR-007 | Согласование наблюдений нескольких агентов | [POC-011](../../research/technical-experiments.md#poc-011) |
| ADR-008 | Инкрементальное чтение тиков | [POC-003](../../research/technical-experiments.md#poc-003), [POC-007](../../research/technical-experiments.md#poc-007) |
| ADR-009 | Ценовые и финансовые MAE/MFE | [POC-003](../../research/technical-experiments.md#poc-003), [POC-008](../../research/technical-experiments.md#poc-008), [POC-010](../../research/technical-experiments.md#poc-010) |
| ADR-010 | Денежные расчёты, издержки, конвертация | Эталонные операции и [POC-010](../../research/technical-experiments.md#poc-010) |
| ADR-011 | Временные шкалы и DST | [POC-009](../../research/technical-experiments.md#poc-009), [POC-016](../../research/technical-experiments.md#poc-016) |
| ADR-012 | Происхождение, полнота и конфликты | Примеры пропусков и неоднозначных данных |
| ADR-013 | Границы сеточных корзин | Разнонаправленные циклы, частичные закрытия |
| ADR-014 | Версии, SET и назначения агентов | Смешанные позиции и пересмотр периодов |
| ADR-015 | Реконструкция истории | [POC-005](../../research/technical-experiments.md#poc-005), [POC-009](../../research/technical-experiments.md#poc-009), [POC-010](../../research/technical-experiments.md#poc-010), [POC-012](../../research/technical-experiments.md#poc-012) |
| ADR-016 | Хранение тиков и траекторий | Объём, срок, возможность перерасчёта |
| ADR-017 | Аутентификация и защита данных | Отзыв ключа, изоляция, восстановление |
| ADR-018 | Границы Live Dashboard и автономных отчётов | [POC-013](../../research/technical-experiments.md#poc-013) |
| ADR-019 | Детерминированные демонстрационные данные | Согласованность сводки и первичных событий |
| ADR-020 | Версии алгоритмов и пересчёт | Воспроизводимость старого отчёта |
| ADR-021 | Какие интервалы исполнения доступны и как их показывать | [POC-014](../../research/technical-experiments.md#poc-014), [POC-015](../../research/technical-experiments.md#poc-015), [POC-017](../../research/technical-experiments.md#poc-017), [POC-018](../../research/technical-experiments.md#poc-018) |
| ADR-022 | [Приоритетная очередь прогрева](ADR-022-priority-warmup.md) · Accepted 20.12.2026 | [WARM-06](../../research/priority-queue-results.md), [WARM-07](../../research/guard-warm-results.md) |
