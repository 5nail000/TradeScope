# TASK-045 · Состав профиля и удаление наблюдателя

## Результат

Done · локальная проверка [AUD-001](../audits/dialog-014.md), NFR-SAFE-001/002 и ADR-003. Разделены отзыв доступа, удаление A и проверка восстановленного профиля. При лишнем или недостающем EA модель блокирует переход. Для VPS нужны отдельные фактические свидетельства.

## Границы

Синтетические описи выделенного демостенда. Модель сравнивает предоставленные факты и ничего не запускает. Физическая миграция, чтение состояния рабочего терминала и проверка реального хостинга не проводились. Решение ADR-003 сохраняет статус Proposed.

## Критерии завершения

- [x] Сверить состав местного и удалённого профилей до и после опыта, включая URL и разрешения.
- [x] Исключить лишнюю или пропавшую программу, вторую активную копию и подмену сеанса. Отзыв доступа без удаления A не завершает проверку.

## Проверки

`python -m unittest discover -s experiments/python -p test_profile_gate.py` · 10 из 10. [Примеры и ограничения](../research/profile-gate-results.md).

## Передача

Добавлены experiments/python/profile_gate.py и test_profile_gate.py. Обновлены docs/architecture/adr/ADR-003-observers.md, docs/specification/06-agent-architecture.md, docs/research/technical-experiments.md, docs/research/dialog-005-gates.md, docs/specification/19-acceptance-criteria.md, experiments/README.md, docs/specification/20-traceability.md, PROJECT_STATUS.md, CHANGELOG.md. Добавлены этот документ и VPS-03. Следующий шаг — сверить покрытие всех 23 замечаний аудита и зафиксировать остающиеся условия допуска перед Dialog 015.
