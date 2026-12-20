# TASK-065 · Изоляция старых измерителей на B

[Статус](../../PROJECT_STATUS.md) · [Инцидент WARM-13](../research/split-gate-results.md) · [Результаты BENCH-01](../research/bench-profile-results.md)

## Результат

Dialog 005 · Done для офлайн-части. Запуски восстановления D и записи тиков теперь проверяют прежние профили и открывают связанные программы без совместного доступа. При отказе подготовки эксперимент не запускается. Применяется к стенду [POC-003](../research/technical-experiments.md#poc-003) и не меняет [ADR-022](../architecture/adr/ADR-022-priority-warmup.md).

## Границы

Только скрипты экспериментов, тесты и документы. На закрытой B разрешены чтение и временные дескрипторы. Синтетический тест прерывается до запуска терминала. Реальная загрузка профиля с новой защитой вынесена в следующий опыт.

## Критерии завершения

- [x] При открытой защите второй процесс не читает прежние программы и не открывает старые графики на запись.
- [x] Смешанные и неполные свидетельства ролей не допускают старта D.
- [x] Оба скрипта испытаны с прерыванием до запуска MT5, прежние файлы сохранились.
- [x] Проверена опись закрытой B, ограничения зафиксированы.

## Проверки

| Команда или проверка | Условия и результат |
|---|---|
| python -m unittest discover -s experiments/python -p test_bench_profile.py -v | Первые семь проверок прошли отдельно. Все девять после расширения проверены в общей серии |
| python -m unittest discover -s experiments/python | 493/493 на Windows, включая файловую блокировку из второго процесса |
| [Enter-BenchGuard](../../experiments/README.md#bench-01) | 96 профилей, 935 дескрипторов. Совпали SHA-256 всех 1 024 файлов описи до и после |
| Test-BenchReady | 25/25 сохранённых серий с завершением, 304 сигнала |
| python experiments/python/document_checks.py и git diff --check | Дополнительно проверены новые файлы, ссылки, ID, секреты и пробелы |

## Передача

Добавлены experiments/bench-profile.ps1, experiments/python/test_bench_profile.py, docs/research/bench-profile-results.md и эта задача. Обновлены experiments/run-recover-warm.ps1, experiments/run-tick-probe.ps1, experiments/README.md, docs/research/dialog-005-gates.md, docs/research/split-gate-results.md, docs/research/technical-experiments.md, PROJECT_STATUS.md и CHANGELOG.md.

Далее проверить фактическую загрузку на B при раздельном замере операций со служебными записями. Новых решений по архитектуре продукта нет.
