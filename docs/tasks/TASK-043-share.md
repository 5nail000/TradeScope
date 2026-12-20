# TASK-043 · Что раскрывают два отчёта

## Результат

Done · локальная проверка [AUD-022](../audits/dialog-014.md), FR-REPORT-001, NFR-SEC-005 и NFR-OUT-001. Две синтетические выгрузки раскрыли −731,29 USD по разности итогов. Добавлены предварительный просмотр для владельца и пример обобщённого профиля.

## Границы

Синтетика, локальная проверка известных пересечений по устойчивым ключам. Пороги выбраны только для демонстрации. Реестра выданных файлов и защиты от сопоставления по внешним данным нет. Анонимность не гарантируется. Файлы никому не передавались.

## Критерии завершения

- [x] Сопоставить две подробные выгрузки и одну уникальную строку.
- [x] Проверить весь HTML на скрытые метки и исключённую позицию. Проверить блокировку небольшой и пересекающейся сводок.

## Проверки

`python -m unittest discover -s experiments/python -p test_share_lab.py` · 6 из 6. [Примеры и ограничения](../research/share-results.md).

## Передача

Добавлены experiments/python/share_lab.py, test_share_lab.py, experiments/web/verify-disclosure.cjs и experiments/preview/TradeScope-Disclosure.html. Обновлены docs/specification/16-security.md, docs/research/technical-experiments.md, experiments/README.md, docs/specification/20-traceability.md, PROJECT_STATUS.md, CHANGELOG.md. Добавлены этот документ и SHARE-01. Следующий шаг — проверить AUD-023, согласованность единиц и критерии нагрузки на синтетике.
