# TASK-070 · Журнал выдач и восстановление после вердикта в MT5

[Статус](../../PROJECT_STATUS.md) · [Результаты WARM-18](../research/journal-warm-results.md) · [Предыдущая модель](../research/grant-journal-results.md)

## Результат

Dialog 005 · Done для одной заданной точки аварии. На изолированном стенде B резерв восстановил историю по локальным записям основного диспетчера. Соблюдён порядок допуска [ADR-022](../architecture/adr/ADR-022-priority-warmup.md).

## Границы

Один архивный запуск 12 пассивных измерителей под инвестором с выключенной автоторговлей и защитой BENCH-01. Прерван только основной тестовый советник. Работа с VPS, повторная авария, испытание на живых котировках и производственная реализация не входят в задачу.

## Критерии завершения

- [x] Выдача и вход зафиксированы до чтения на каждом месте.
- [x] Основной прерван после фиксации вердикта и до записи освобождения. Сохранены две записи назначения.
- [x] Резерв сверил историю и метки, во втором поколении приняты десять свежих результатов.
- [x] Проверены состав, сохранность 6 390 файлов, содержимое архива, цена обработки и остановка терминала.

## Проверки

| Проверка | Условия и результат |
|---|---|
| MetaEditor | JournalWarm, PrefetchWarm, CostWarm, RecoverWarm без ошибок и предупреждений |
| [Команды WARM-18](../../experiments/README.md#warm-18) | Один запуск MT5 6414, код выхода 0. Сверены все 49 записей и 6 913 строк двух поколений |
| python -m unittest discover -s experiments/python -p test_journal_report.py -v | 5/5 на синтетических данных |
| python -m unittest discover -s experiments/python | 538/538 на Windows за 88,043 с |
| python experiments/python/document_checks.py и git diff --check | Дополнительно проверены новые файлы, ссылки, ID, секреты и пробелы |

## Передача

Под experiments добавлены mql5/JournalWarm.mq5, mql5/GrantBook.mqh, python/journal_report.py и python/test_journal_report.py. Изменены mql5/RecoverWarm.mq5, mql5/SplitGate.mqh, bench-profile.ps1, bench-evidence.ps1, run-recover-warm.ps1, python/recover_report.py, python/cost_report.py, python/test_bench_profile.py и README.md. Добавлены эта задача и docs/research/journal-warm-results.md. Обновлены docs/research/grant-journal-results.md, docs/research/technical-experiments.md, docs/research/dialog-005-gates.md, docs/specification/06-agent-architecture.md, PROJECT_STATUS.md и CHANGELOG.md.

Далее проверить затраты на повторную сверку журнала и две транзакции, сохранив аварийную границу.
