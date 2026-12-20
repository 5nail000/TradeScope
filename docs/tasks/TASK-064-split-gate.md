# TASK-064 · Проверка файла вне блокировки очереди D

[Статус](../../PROJECT_STATUS.md) · [POC-003](../research/technical-experiments.md#poc-003) · [Отчёт WARM-13](../research/split-gate-results.md)

## Результат

Dialog 005 · Done. Разработчик может проверить, как смена поколения между открытием файла и фиксацией результата влияет на готовность. Основание — [WARM-12](../research/integrity-results.md) и порядок допуска [ADR-022](../architecture/adr/ADR-022-priority-warmup.md).

## Границы

Только эксперименты, документы и пассивный демостенд B с выключенной автоторговлей. Два риска — устаревшее назначение и изменение открытого файла. Живой поток, производственный допуск и выбор ADR-008 остаются открытыми.

## Критерии завершения

- [x] Сопоставлены непрерывное и суммарное время внутри блокировки на одинаковом архиве.
- [x] Соседний график проверил доступ к файлу до и во время сверки. После смены поколения ни одной публикации старого результата, в новом готовы 10 из 10.
- [x] Обнаружены все восемь искажений, неверный хеш и старое назначение. При неполноте итог 9 из 10.
- [x] Зафиксированы результаты, побочный запуск, ограничения и следующая проверка.

## Проверки

| Проверка | Условия и результат |
|---|---|
| MetaEditor | SplitWarm и IntegrityWarm по 0 ошибок и предупреждений |
| [Команды WARM-13](../../experiments/README.md#warm-13) | 5 зачтённых запусков, 70 решений и 1 сброс. Один посторонний профиль B исключён, последствия указаны в отчёте |
| python experiments/python/integrity_report.py | Повторно сверены 3 архива WARM-12 |
| python experiments/python/split_report.py private/split private/load-split.tsv private/split.sqlite private/load/replay.tsv | Подтверждена сохранность предыдущей серии, 901 запись |
| python -m unittest discover -s experiments/python | 484/484, включая 4 новых проверки |
| python experiments/python/document_checks.py и git diff --check | Дополнительно проверены новые файлы, ссылки, ID, секреты и пробелы |

## Передача

Под experiments добавлены mql5/SplitWarm.mq5, mql5/SplitGate.mqh, python/split_timing.py и python/test_split_timing.py. Изменены mql5/RecoverWarm.mq5, mql5/IntegrityGate.mqh, python/integrity_report.py, python/test_integrity_report.py, run-recover-warm.ps1 и README.md. Добавлены эта задача и docs/research/split-gate-results.md. Обновлены docs/research/technical-experiments.md, docs/research/dialog-005-gates.md, docs/specification/06-agent-architecture.md, PROJECT_STATUS.md и CHANGELOG.md.

Далее проверить выбор тестового профиля B и защиту от повторного старта прежних измерителей офлайн.
