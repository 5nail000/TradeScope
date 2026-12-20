# TASK-107 — Повторное использование страниц в пределах транзакции

[Статус проекта](../../PROJECT_STATUS.md) · [POC-003](../research/technical-experiments.md#poc-003) · [MAE/MFE](../analytics/mae-mfe.md) · [Реестр ADR](../architecture/adr/README.md)

## Результат

Dialog 005 · Done · 2026-12-20. В [TICKS-17](../research/tick-shared-pages-results.md) исследовано, как сократить повторные выборки при восстановлении TICKS-16. FR-MAE-002, FR-DQ-003. ADR-008 и ADR-009 открыты.

## Границы

Автономная синтетика и временные файлы. Риски — устаревшие страницы после записи, смешение файлов, пропуск ошибки в конце цепочки и рост памяти. Без изменения архитектуры, торговых действий, MT5 и сети.

## Критерии завершения

- [x] Повторное использование ограничено фазой чтения на одном соединении. Проверки расписания, цепочки и покрытия сохранены.
- [x] Проверены перезапуски, повреждение между записями и при повторном обращении.
- [x] Выполнены парные измерения времени, CPU и рабочего набора, число запросов измерено отдельно.

## Проверки

| Команда | Условия | Результат |
|---|---|---|
| `python -c "from tick_package_report import report; assert report(True) == report(shared=True)"` из experiments/python | Изолированные процессы | Совпадение пяти исходов и трёх причин отказа |
| `python experiments/python/tick_deferred_profile.py --shared-pages` | 9 пар и отдельная трассировка | Совпали все итоговые файлы, в 8 из 9 пар новый режим быстрее |
| `python -m unittest discover -s experiments/python -p "test_tick*.py" -v` | Все тесты тиков, включая 6 новых | 140 из 140 |
| `python experiments/python/document_checks.py` и `python -m unittest discover -s experiments/python -p test_document_checks.py` | Связи, идентификаторы и разметка MT5 Guide | Замечаний нет, 3 из 3 |

Полная серия всех модулей проекта на этом этапе не запускалась.

## Передача

Добавлены `test_tick_shared_pages.py` и отчёт TICKS-17. Изменены `tick_versions.py`, `tick_witness.py`, `tick_late.py`, `tick_recovery.py`, `tick_package.py`, `tick_package_report.py`, `tick_package_profile.py` и `tick_deferred_profile.py`. Обновлены инструкция экспериментов, предыдущий отчёт, реестр исследований, условия Dialog 005, указатель MT5 Guide, статус и история. Далее сравнить параллельное восстановление десяти журналов при разных ограничениях нагрузки.
