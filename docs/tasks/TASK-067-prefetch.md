# TASK-067 · Проверка меток очереди после чтения вне блокировки

[Статус](../../PROJECT_STATUS.md) · [WARM-14](../research/queue-cost-results.md) · [Итоги WARM-15](../research/prefetch-results.md)

## Результат

Dialog 005 · Done. В экспериментальном диспетчере первое чтение двух меток вынесено из общей блокировки. Перед решением заново проверяются назначение и содержимое. [ADR-022](../architecture/adr/ADR-022-priority-warmup.md) не менялся.

## Границы

Один запуск на архиве в демо-копии B под инвестором с выключенной автоторговлей и защитой BENCH-01. Подмены затрагивали только отдельную тестовую сессию. Живые тики и аварии в момент публикации не проверялись.

## Критерии завершения

- [x] Обе подмены с корректными контрольными суммами обнаружены.
- [x] Старый результат не опубликован. В новом поколении готовы 10 из 10, с архивом совпали все 5 656 строк.
- [x] Время внутри и вне блокировки разделено. Выборки сравниваются без искусственных пауз.
- [x] Подтверждены 11 ролей и сохранность 6 240 прежних файлов.

## Проверки

| Проверка | Условия и результат |
|---|---|
| MetaEditor | PrefetchWarm, CostWarm, SplitWarm, RecoverWarm без ошибок и предупреждений |
| [Команды WARM-15](../../experiments/README.md#warm-15) | Один запуск MT5 6414, код выхода 0, сравнительный анализ двух архивов и 13 новых трасс |
| python -m unittest discover -s experiments/python -p test_prefetch_report.py | 8/8 синтетических проверок |
| python -m unittest discover -s experiments/python | Из 510 проверок прошли 509, тест ссылок запущен до добавления этой карточки и заголовка инструкции. После их добавления проверен отдельно |
| python experiments/python/document_checks.py и git diff --check | Дополнительно проверены новые файлы, ссылки, ID, секреты и пробелы |

## Передача

Под experiments добавлены mql5/PrefetchWarm.mq5, mql5/PrefetchProbe.mqh, python/prefetch_report.py и python/test_prefetch_report.py. Изменены mql5/RecoverWarm.mq5, mql5/SplitGate.mqh, bench-profile.ps1, run-recover-warm.ps1, python/test_bench_profile.py и README.md. Добавлены эта задача и docs/research/prefetch-results.md. Обновлены docs/research/queue-cost-results.md, docs/research/technical-experiments.md, docs/research/dialog-005-gates.md, docs/specification/06-agent-architecture.md, PROJECT_STATUS.md и CHANGELOG.md.

Далее проверить офлайн сбой между вердиктом и обновлением очереди.
