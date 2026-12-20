# TASK-044 · Критерии нагрузки и редкие паузы

## Результат

Done · локальная проверка [AUD-023](../audits/dialog-014.md), NFR-PERF-001–005. Уточнены бюджеты в байтах и добавлена проверка максимальной паузы. Даже при P99 0,1 мс единичное ожидание 4 с отклоняет опыт. Неполные измерения не подтверждают пригодность.

## Границы

Это предложение для согласования до POC-004. Пороги выбраны для проверки правила, промышленная приёмка и сравнение живой торговли не проводились. Показания о потерях и целостности должны поступать из независимого протокола. Отдельная проверка не доказывает изоляцию торговли.

## Критерии завершения

- [x] Проверить P99 при одной паузе 4 с и сумму памяти ролей на одном отсчёте.
- [x] Проверить малые выборки, границы в байтах, потерю контроля и чередование серий.

## Проверки

`python -m unittest discover -s experiments/python -p test_load_gate.py` · 9 из 9. [Примеры и ограничения](../research/load-gate-results.md).

## Передача

Добавлены experiments/python/load_gate.py и test_load_gate.py. Обновлены docs/specification/04-non-functional-requirements.md, docs/testing/verification-plan.md, docs/specification/19-acceptance-criteria.md, docs/research/technical-experiments.md, experiments/README.md, docs/specification/20-traceability.md, PROJECT_STATUS.md, CHANGELOG.md. Добавлены этот документ и PERF-01. Следующий шаг — проверить AUD-001, комплектность окружения до и после удаления A только на синтетических описях.
