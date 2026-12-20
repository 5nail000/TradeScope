# TASK-074 · Пропущенные уведомления и повторные попытки входа в MT5

[Статус](../../PROJECT_STATUS.md) · [Результаты WARM-22](../research/repair-warm-results.md) · [Команды WARM-22](../../experiments/README.md#warm-22)

## Результат

Dialog 005 · Done для одного защищённого запуска. Диспетчеры повторили все 12 пропущенных уведомлений по действующим назначениям. Два запоздалых сигнала не вызвали повторного входа. Принцип [ADR-022](../architecture/adr/ADR-022-priority-warmup.md) сохранён.

## Границы

Архив LOAD-03, сохранённый WARM-20 и отдельная сборка для инвесторской демо-копии B при выключенной автоторговле с защитой BENCH-01. Пропущены первые отправки, основной диспетчер прерван после первого вердикта. Остальные программы и файлы прежних серий не изменялись на стенде. Проверка не охватывает повреждение диска, живой поток и постоянную потерю повторных сигналов.

## Критерии завершения

- [x] Сверены исходные номера выдачи и номера следующих проходов под общей блокировкой для всех 12 сигналов.
- [x] Два запоздалых сигнала отклонены после выхода читателя до вердикта. Ложное уведомление старого поколения не открыло чтение.
- [x] Для каждого штатного входа сопоставлены попытки, вызовы таймера и отметка захвата. Всего 14 попыток.
- [x] Проверены 49 записей, готовность 10/10, архивные данные, журнал загрузок, хеш программы и сохранность 6 888 прежних файлов по описи.

## Проверки

| Команда | Условия и результат |
|---|---|
| MetaEditor, RepairWarm и контрольная EntryWarm | 0 ошибок и предупреждений |
| run-recover-warm.ps1 -Repair -Scenarios 0 и repair_report.py | MT5 6414, отдельная B, завершение с кодом 0, сравнение с WARM-20 |
| python -m unittest discover -s experiments/python -p test_repair_report.py -v | 9/9 синтетических проверок |
| python -m unittest discover -s experiments/python -p test_bench_profile.py -k repair -v | 1/1 проверка запуска без реального терминала |
| python -m unittest discover -s experiments/python | На Windows 575/575 за 103,378 с |
| python experiments/python/document_checks.py и git diff --check | Дополнительно проверены новые файлы, ссылки, ID, секреты и пробелы |

## Передача

Под experiments добавлены mql5/RepairWarm.mq5, mql5/RepairProbe.mqh, python/repair_report.py и python/test_repair_report.py. Изменены mql5/EntryProbe.mqh, mql5/RecoverWarm.mq5, mql5/SplitGate.mqh, bench-profile.ps1, run-recover-warm.ps1, python/test_bench_profile.py и README.md. Добавлены эта задача и docs/research/repair-warm-results.md. Обновлены docs/research/notice-recovery-results.md, docs/research/dialog-005-gates.md, docs/research/technical-experiments.md, docs/specification/06-agent-architecture.md, PROJECT_STATUS.md и CHANGELOG.md.

Далее проверить офлайн восстановление десяти журналов тиков из принятых результатов прогрева при одиночном сбое. Допуска в рабочую среду нет.
