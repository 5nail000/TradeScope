# TASK-076 · Пересмотр MAE/MFE перекрывающихся позиций

[Статус](../../PROJECT_STATUS.md) · [Результаты TICKS-04](../research/tick-excursion-results.md) · [Команды](../../experiments/README.md#ticks-04)

## Результат

Dialog 005 · Done для двух сценариев [POC-003](../research/technical-experiments.md#poc-003) и синтетических проверок [TEST-MAE-001](../specification/20-traceability.md#test-mae-001). В офлайн-расчёте статусы покрытия и включение в выборку пересматриваются по интервалам позиций. Связанные требования FR-MAE-001, FR-MAE-002, FR-DQ-002 и FR-DQ-003. Решений по ADR-008 и ADR-009 не принимали.

## Границы

Учебные закрытые позиции с постоянной базой, архивы LOAD-03, WARM-20 и WARM-22 только для чтения. Временные SQLite по [TICKS-03](../research/tick-recovery-results.md). Реальные сделки, денежные метрики, живая доставка тиков и работа в MT5 в эту серию не входят. Производственный аналитический модуль не создавался.

## Критерии завершения

- [x] Сверены две стороны исполнения, первое достижение экстремума и порядок внутри одной миллисекунды. Проверены неизвестный порядок и закрытие до первого тика спорной группы.
- [x] Оба режима чтения дают 8/8 в контроле и 6/8 в каждом из двух отдельных опытов. Пять позиций на других инструментах и одна предшествующая позиция того же символа не изменились.
- [x] На спорном интервале полные значения исключены и при изменении MAE, и при совпадающих числах с разной кратностью.
- [x] Сравнение точных цен и пунктов отделено от округления представления TICKS-02. Проверены подтверждённый ноль, отсутствие цены, пункта и входного потока.

## Проверки

| Команда | Условия и результат |
|---|---|
| python experiments/python/tick_excursion_report.py $control $run20 $run22 | Три инструмента, восемь учебных позиций, два режима чтения и два отдельных поздних изменения. Синтетическая SELL и повтор идентичного тика |
| python -m unittest discover -s experiments/python -p test_tick_excursions.py -v | Синтетические проверки, 11/11 |
| python -m unittest discover -s experiments/python | На Windows 599/599 за 104,005 с |
| python experiments/python/document_checks.py и git diff --check | Дополнительно проверены новые файлы, ссылки, ID, секреты и пробелы |

## Передача

Добавлены experiments/python/tick_excursions.py, experiments/python/tick_excursion_report.py, experiments/python/test_tick_excursions.py, docs/research/tick-excursion-results.md и эта задача. Обновлены experiments/README.md, docs/research/tick-recovery-results.md, docs/research/technical-experiments.md, docs/research/dialog-005-gates.md, docs/analytics/mae-mfe.md, docs/specification/20-traceability.md, PROJECT_STATUS.md и CHANGELOG.md.

Далее проверить сохранённую очередь при синтетическом всплеске POC-006, перезапуске и потере подтверждения после фиксации. Допуска в рабочую среду нет.
