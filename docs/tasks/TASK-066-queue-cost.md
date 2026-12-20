# TASK-066 · Время операций очереди D на защищённом стенде

[Статус](../../PROJECT_STATUS.md) · [BENCH-01](../research/bench-profile-results.md) · [Итоги WARM-14](../research/queue-cost-results.md)

## Результат

Dialog 005 · Done. Для выбора следующей оптимизации очереди D выделено время обработки меток, проверок занятости, журналирования и сохранения решения. Сохранены [приоритеты ADR-022](../architecture/adr/ADR-022-priority-warmup.md) и проверка архива [WARM-13](../research/split-gate-results.md).

## Границы

Один запуск отдельной инвесторской демо-копии B при выключенной автоторговле. Риск повторной загрузки прежнего профиля проверяется по имени новой программы, отметкам всех ролей, списку символов, журналу и описи файлов. Намеренных аварий, тестов живого потока и переноса на VPS в этом опыте нет.

## Критерии завершения

- [x] Сверены старт и выход 11 ролей, сохранность 6 108 предыдущих файлов и отсутствие лишних файлов вне каталогов серии в пределах описи.
- [x] Готовы десять инструментов. Архив из 5 656 строк совпал. Процесс завершился с кодом 0.
- [x] Для 256 операций удалось проверить порядок и принадлежность к замерам. Вложенное время контрольных сумм учтено один раз.
- [x] Автоматические проверки отвергают конфликт ролей, изменение списка символов, подмену отметки и невозможные интервалы.

## Проверки

| Проверка | Условия и результат |
|---|---|
| MetaEditor | CostWarm, RecoverWarm, CascadeWarm, IntegrityWarm, SplitWarm по 0 ошибок и предупреждений |
| [Команды WARM-14](../../experiments/README.md#warm-14) | Один запуск MT5 6414, отдельная сверка архива, файлов и назначений. После запуска формирование исходной описи перенесено за создание постоянных файлов блокировки для пустого стенда. На B эти файлы уже существовали |
| python -m unittest discover -s experiments/python -p test_cost_report.py -v | 6/6 синтетических проверок анализатора |
| python -m unittest discover -s experiments/python | 501/501 на Windows, включая две новые проверки запуска и привязки программы |
| python experiments/python/document_checks.py и git diff --check | Дополнительно проверены новые файлы, ссылки, ID, секреты и пробелы |

## Передача

Под experiments добавлены mql5/CostWarm.mq5, mql5/CostTrace.mqh, bench-evidence.ps1, python/cost_report.py и python/test_cost_report.py. Изменены mql5/RecoverWarm.mq5, mql5/SplitGate.mqh, bench-profile.ps1, run-recover-warm.ps1, python/test_bench_profile.py и README.md. Добавлены эта задача и docs/research/queue-cost-results.md. Обновлены docs/research/bench-profile-results.md, docs/research/technical-experiments.md, docs/research/dialog-005-gates.md, docs/specification/06-agent-architecture.md, PROJECT_STATUS.md и CHANGELOG.md.

Далее проверить первые чтения двух служебных меток вне блокировки, включая смену поколения и замену метки. Архитектурных решений по результатам одного запуска не принято.
