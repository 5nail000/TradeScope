# TASK-075 · Изоляция журналов тиков после прогрева D

[Статус](../../PROJECT_STATUS.md) · [Результаты TICKS-03](../research/tick-recovery-results.md) · [Команды](../../experiments/README.md#ticks-03)

## Результат

Dialog 005 · Done для офлайн-модели [POC-003](../research/technical-experiments.md#poc-003) и [POC-007](../research/technical-experiments.md#poc-007). Выход последнего принятого поколения [WARM-22](../research/repair-warm-results.md) сверяется с эталоном и попадает в десять независимых временных журналов. Прежний вердикт не переносится. Изменений ADR нет.

## Границы

Сохранённые архивы LOAD-03, WARM-20 и WARM-22 только для чтения. Отдельная временная копия на каждый сценарий. Моделируются два интервала опроса и повторное открытие SQLite на середине окна и после завершения. Сбои вносятся после проверки входного архива. Не запускались терминал, живая серия, десять конкурентных сборщиков и физическое повреждение диска. Метрики позиций в этот этап не входят.

## Критерии завершения

- [x] Сверены входные назначения, порядок и кратность 5 656 тиков из второго поколения. Контроль подтверждает 20/20 потоков и 15 050 записей журналов.
- [x] При нарушении целостности одной страницы оба режима инструмента блокируются, повреждённая база не перезаписывается.
- [x] Поздние строки внутри и за пределами перекрытия сохраняют обе версии и ограничивают подтверждение границей до спорной миллисекунды.
- [x] Во всех трёх опытах результаты и хеши девяти других журналов совпадают с контролем. Повторное открытие сохраняет статус каждого потока.

## Проверки

| Команда | Условия и результат |
|---|---|
| python experiments/python/tick_recovery_report.py $control $run20 $run22 | Контроль и три сценария пройдены на архиве WARM-22 |
| python -m unittest discover -s experiments/python -p test_tick_recovery.py -v | Синтетические проверки, 13/13 |
| python -m unittest discover -s experiments/python | На Windows 588/588 за 107,238 с |
| python experiments/python/document_checks.py и git diff --check | Дополнительно проверены новые файлы, ссылки, ID, секреты и пробелы |

## Передача

Добавлены experiments/python/tick_recovery.py, experiments/python/tick_recovery_report.py, experiments/python/test_tick_recovery.py, docs/research/tick-recovery-results.md и эта задача. Обновлены experiments/README.md, docs/research/repair-warm-results.md, docs/research/tick-journal-results.md, docs/research/technical-experiments.md, docs/research/dialog-005-gates.md, docs/specification/06-agent-architecture.md, PROJECT_STATUS.md и CHANGELOG.md.

Далее проверить офлайн границы применимости MAE/MFE перекрывающихся учебных позиций при позднем конфликте. Рабочий допуск не рассматривался.
