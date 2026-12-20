# TASK-073 · Восстановление уведомлений очереди D по журналу

[Статус](../../PROJECT_STATUS.md) · [Результаты WARM-21](../research/notice-recovery-results.md) · [Команды WARM-21](../../experiments/README.md#warm-21)

## Результат

Dialog 005 · Done для офлайн-модели. Проверен повтор сигнала о действующем назначении без новой выдачи места и без изменения приоритета [ADR-022](../architecture/adr/ADR-022-priority-warmup.md).

## Границы

[Сохранённая серия WARM-20](../research/entry-warm-results.md) только для чтения, временные SQLite и синтетические сценарии. Воспроизведён порядок событий. Время их исполнения и доставку файлов в MT5 не моделировали. Терминал не запускался. В рабочий контур изменения не вносились.

## Критерии завершения

- [x] Сопоставлены штатная доставка, потеря, повтор и задержка на 49 событиях. Совпали итоговые контрольные суммы журналов модели.
- [x] Восстановлены 12 сигналов при полной потере. Повторный проход при видимом сигнале не создаёт ещё одно назначение или событие.
- [x] Опоздавшие сигналы после смены поколения и дубликаты после входа не дают повторного входа. Противоречие очереди и журнала останавливает допуск.
- [x] Два последовательных отказа диспетчера при двух удерживаемых местах не освободили их преждевременно.

## Проверки

| Команда | Условия и результат |
|---|---|
| python experiments/python/notice_report.py $control $run20 | Сохранённая серия. По 12 входов и 10 готовых инструментов во всех четырёх сценариях |
| python -m unittest discover -s experiments/python -p test_notice_recovery.py -v | Синтетические проверки, 11/11 |
| python -m unittest discover -s experiments/python | На Windows 565/565 за 100,159 с |
| python experiments/python/document_checks.py и git diff --check | Дополнительно проверены новые файлы, ссылки, ID, секреты и пробелы |

## Передача

Добавлены experiments/python/notice_recovery.py, experiments/python/notice_report.py, experiments/python/test_notice_recovery.py, docs/research/notice-recovery-results.md и эта задача. Обновлены experiments/README.md, docs/research/entry-warm-results.md, docs/research/dialog-005-gates.md, docs/research/technical-experiments.md, docs/specification/06-agent-architecture.md, PROJECT_STATUS.md и CHANGELOG.md.

Следующий шаг — проверить пропуск отправки после назначения и повторный сигнал в отдельной сборке на защищённой B. Измерить задержки таймера и количество попыток захвата. Рабочий допуск не рассматривался.
