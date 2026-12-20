# TASK-071 · Затраты журнала при восстановлении очереди D

[Статус](../../PROJECT_STATUS.md) · [Результаты WARM-19](../research/tail-warm-results.md) · [Сравнение WARM-18](../research/journal-warm-results.md)

## Результат

Dialog 005 · Done для одного защищённого запуска. Диспетчер повторно использует своё соединение и проверяет только новые записи после сверки последней известной строки. На передаче полномочий и при завершении проверяется весь журнал. Порядок [ADR-022](../architecture/adr/ADR-022-priority-warmup.md) сохранён.

## Границы

Архив LOAD-03, выделенная демо-копия B под инвестором с выключенной автоторговлей и защитой BENCH-01. Прерван основной тестовый советник. Изменение срока жизни соединений читателей, работа с VPS, повторная авария и живой поток не проверялись.

## Критерии завершения

- [x] Сохранены две отдельные транзакции и повторная сверка обеих меток.
- [x] Открытие, проверка, запись и фиксация выделены для всех 49 добавлений.
- [x] Резерв повторно проверил историю и прогрел все десять инструментов. Итоговый хеш совпал.
- [x] Сопоставлены измерения WARM-18 и WARM-19, проверены 12 ролей и 6 539 прежних файлов.

## Проверки

| Проверка | Условия и результат |
|---|---|
| MetaEditor | TailWarm, JournalWarm, PrefetchWarm, RecoverWarm без ошибок и предупреждений |
| [Команды WARM-19](../../experiments/README.md#warm-19) | Один новый запуск MT5 6414, код выхода 0. Анализ обеих сохранённых серий и 49 замеров |
| python -m unittest discover -s experiments/python -p test_tail_report.py -v | 7/7 на синтетических данных, включая ограничения записи в SQLite |
| python -m unittest discover -s experiments/python | 546/546 на Windows за 91,016 с |
| python experiments/python/document_checks.py и git diff --check | Дополнительно проверены новые файлы, ссылки, ID, секреты и пробелы |

## Передача

Под experiments добавлены mql5/TailWarm.mq5, mql5/TailBook.mqh, python/tail_report.py и python/test_tail_report.py. Изменены mql5/GrantBook.mqh, mql5/RecoverWarm.mq5, mql5/SplitGate.mqh, bench-profile.ps1, run-recover-warm.ps1, python/test_bench_profile.py и README.md. Добавлены эта задача и docs/research/tail-warm-results.md. Обновлены docs/research/journal-warm-results.md, docs/research/technical-experiments.md, docs/research/dialog-005-gates.md, docs/specification/06-agent-architecture.md, PROJECT_STATUS.md и CHANGELOG.md.

Далее проверить открытие соединений читателей за пределами общей блокировки с сохранением проверки прав на чтение.
