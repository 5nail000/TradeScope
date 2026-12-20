# TASK-072 · Вход читателей в очередь D при смене поколения

[Статус](../../PROJECT_STATUS.md) · [Результаты WARM-20](../research/entry-warm-results.md) · [Команды WARM-20](../../experiments/README.md#warm-20)

## Результат

Dialog 005 · Done для одного защищённого запуска. Читатели открывают базу до захвата очереди. Решение о допуске остаётся под общей блокировкой. Подготовка соединения по ложному уведомлению не позволила начать чтение. Порядок [ADR-022](../architecture/adr/ADR-022-priority-warmup.md) сохранён.

## Границы

Архив LOAD-03 и сохранённый результат WARM-19. Только выделенная копия B под инвестором с выключенной автоторговлей и защитой BENCH-01. Прерывание основного советника после вердикта. Без живого потока, торговли, VPS и изменения списка символов. Потеря уведомления в этом запуске не моделировалась.

## Критерии завершения

- [x] Измерены открытие базы, ожидание и работа под блокировкой по каждому из 12 штатных входов.
- [x] Сопоставлены одинаковые операции SQLite с WARM-19.
- [x] Подготовленное соединение по ложному уведомлению закрыто без входа, данных или вердикта. Та же роль выполнила штатный вход в новом поколении.
- [x] Сверены 49 записей, готовы 10 из 10 инструментов. Проверены 12 ролей и 6 701 прежний файл.

## Проверки

| Проверка | Условия и результат |
|---|---|
| MetaEditor, EntryWarm и три прежние сборки | 0 ошибок и предупреждений |
| run-recover-warm.ps1 -Entry -Scenarios 0 и entry_report.py | MT5 6414, сравнение сохранённых серий, 13 уведомлений и 12 допущенных входов |
| python -m unittest discover -s experiments/python -p test_entry_report.py | 7/7 |
| python -m unittest discover -s experiments/python | 554/554 на Windows за 94,556 с |
| python experiments/python/document_checks.py и git diff --check | Дополнительно проверены новые файлы, ссылки, ID, секреты и пробелы |

## Передача

Под experiments добавлены mql5/EntryWarm.mq5, mql5/EntryProbe.mqh, python/entry_report.py и python/test_entry_report.py. Изменены mql5/RecoverWarm.mq5, mql5/TailBook.mqh, mql5/SplitGate.mqh, bench-profile.ps1, run-recover-warm.ps1, python/test_bench_profile.py и README.md. Добавлены эта задача и docs/research/entry-warm-results.md. Обновлены docs/research/tail-warm-results.md, docs/research/technical-experiments.md, docs/research/dialog-005-gates.md, docs/specification/06-agent-architecture.md, PROJECT_STATUS.md и CHANGELOG.md.

Далее проверить офлайн восстановление назначения по журналу при утрате, повторе и задержке уведомлений.
