# TASK-068 · Восстановление решения до обновления очереди D

[Статус](../../PROJECT_STATUS.md) · [Результаты WARM-16](../research/verdict-recovery-results.md) · [Правила восстановления](../specification/06-agent-architecture.md)

## Результат

Dialog 005 · Done для офлайн-модели одного прерванного назначения. Разработчик может воспроизвести восстановление до и после записи очереди и проверить отсутствие двойного зачёта. Основание — [WARM-15](../research/prefetch-results.md), [WARM-09](../research/fence-restart-results.md) и [ADR-022](../architecture/adr/ADR-022-priority-warmup.md).

## Границы

Код экспериментов Python, временные базы, тесты и документы. Архивы открывались только для чтения. Промежуточные очереди и подтверждение назначения моделировались. Реализация восстановления в MT5, запуск терминала и проверка живого рынка сюда не входят.

## Критерии завершения

- [x] Сверены сохранённые положительные решения и отказы на обоих местах.
- [x] Повтор не меняет состояние, старое поколение не освобождает новое назначение.
- [x] Противоречия и занятые места проверены. Готовность прежнего поколения не перенесена.
- [x] Прерывание процесса до и после фиксации проверено с повторным открытием базы.

## Проверки

| Проверка | Условия и результат |
|---|---|
| [Команды WARM-16](../../experiments/README.md#warm-16) | 20 решений, 40 восстановлений, 40 повторов без изменений, 100 ожидаемых отказов |
| python -m unittest discover -s experiments/python -p test_verdict_recovery.py -v | 12/12 на Windows, включая четыре аварийных выхода дочернего процесса и конкурирующий резерв |
| python -m unittest discover -s experiments/python | 522/522 на Windows за 83,223 с |
| python experiments/python/document_checks.py и git diff --check | 194 документа, 2 462 ссылки, замечаний нет. Дополнительно проверены новые файлы, якоря, ID, секреты и пробелы |

## Передача

Добавлены experiments/python/verdict_recovery.py, experiments/python/verdict_report.py, experiments/python/test_verdict_recovery.py, эта задача и docs/research/verdict-recovery-results.md. Обновлены experiments/README.md, docs/research/prefetch-results.md, docs/research/technical-experiments.md, docs/research/dialog-005-gates.md, docs/specification/06-agent-architecture.md, PROJECT_STATUS.md и CHANGELOG.md.

Далее проверить накопление нескольких решений и смену назначений в одном журнале независимо от будущей части трассы.
