# TASK-011 · Ключи, история и качество

## Результат

Dialog 007 · Done для проекта решения · [Модель](../specification/08-data-model.md), [целостность](../specification/11-data-integrity.md), [шкалы](../specification/12-time-model.md), [качество](../specification/13-data-quality.md), [импорт](../specification/14-historical-import.md), [словарь](../specification/21-data-dictionary.md) и [термины](../specification/22-glossary.md). FR-DATA-001–003, FR-DQ-001–003, FR-HIST-001, ADR-004, ADR-005, ADR-007, ADR-011, ADR-012 и ADR-015.

## Границы

Проект связей и автономная проекция подтверждённых синтетических страниц. Решения по хранилищу и правилам достоверности внешнего источника остаются открытыми.

## Критерии завершения

Прерванный импорт воспроизводит непрерывный. Старый срез сохраняется, правка отражается в новом. Покрытие тиков не исправляется при повторном чтении проводок.

## Проверки

[PROJ-01](../research/projection-results.md) · 9/9 новых проверок, общая серия 145/145.

## Передача

[Модель импорта](../../experiments/python/history_projection.py) · [Контрольные примеры](../../experiments/python/test_history_projection.py). Далее проект денежной модели, исполнения и TCA в Dialog 008.
