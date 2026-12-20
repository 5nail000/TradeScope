# TASK-115 — Сводка дня и исходные операции одного среза

[Статус](../../PROJECT_STATUS.md) · [Дорожная карта](../../ROADMAP.md) · [Интерфейсы](../specification/10-api.md) · [TEST-DASH-001](../specification/20-traceability.md#test-dash-001)

## Результат

Done · 20.12.2026. По согласованию с владельцем серия офлайн-исследований TICKS завершена на TICKS-24. Следующая цель — рабочая версия. В [OVERVIEW-01](../research/overview-results.md) проверена связь между историей, итогами владельца и расшифровкой до операций. Эталон для Dialog 007–008 и FR-DASH-001–003, 005. Действующие ADR не менялись.

## Границы

Синтетический контроль. Источник CHECK-02, расчёт posted-usd-v2, граничные оценки period-value-v1. Внешняя интеграция, продуктовый сервер, демотерминал и рабочая среда не запускались.

## Критерии завершения

- [x] Сверить общий итог, обе группы, их пересечение, пополнение и правую границу дня.
- [x] Различить отсутствие начальной оценки, непроверенную историю, неизвестную принадлежность и подтверждённый ноль.
- [x] Сохранить доступ к исходной версии детализации после пересмотра комиссии.
- [x] Обновить приоритет продолжения, не закрывая неподтверждённые протоколы MT5.

## Проверки

| Команда | Условия | Результат |
|---|---|---|
| `python experiments/python/overview_case.py` | Временные SQLite, учебный день | Счёт +20, выбор +15 USD, три операции |
| `python -m unittest discover -s experiments/python -p test_overview_lab.py -v` | Сводка и детализация | 8 из 8 |
| `python -m unittest discover -s experiments/python -p NAME` | По очереди `test_statement_lab.py`, `test_history_projection.py`, `test_archive_lab.py`, `test_broker_time.py` | 8, 9, 7 и 16 прошли |

## Передача

Добавлены `overview_lab.py`, `overview_case.py`, `test_overview_lab.py` в experiments/python и отчёт OVERVIEW-01. Обновлены ROADMAP.md, PROJECT_STATUS.md, CHANGELOG.md, experiments/README.md, разделы 10 и 20 спецификации, dialog-005-gates.md и индекс MT5 Guide. Далее сверить доступные поля истории сделок с входами сводки и проверить импорт на обезличенном учебном примере.
