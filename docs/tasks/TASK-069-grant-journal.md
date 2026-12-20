# TASK-069 · Журнал выдач обоих мест очереди D

[Статус](../../PROJECT_STATUS.md) · [Результаты WARM-17](../research/grant-journal-results.md) · [Ограничения WARM-16](../research/verdict-recovery-results.md)

## Результат

Dialog 005 · Done для офлайн-модели. Проверены накопление решений, восстановление без последующих событий и повторная выдача мест с ограничениями [ADR-022](../architecture/adr/ADR-022-priority-warmup.md).

## Границы

Python, временные базы SQLite и чтение сохранённых данных LOAD-03 и WARM-15. Только специально созданные дочерние процессы завершались аварийно. Работа терминала и VPS не проверялась.

## Критерии завершения

- [x] Назначение сохраняется до входа читателя. Оба места используются повторно.
- [x] Восстановление проверено на каждой границе записи без последующих событий.
- [x] При двух отказах история не теряется. Старый результат не изменяет текущую выдачу.
- [x] Отдельно проверены повреждения журнала и занятые места.

## Проверки

| Проверка | Условия и результат |
|---|---|
| [Команды WARM-17](../../experiments/README.md#warm-17) | Восстановлены 45/45 копий, в основном журнале 10 решений |
| python -m unittest discover -s experiments/python -p test_grant_journal.py -v | 10/10 на Windows, 21 аварийный выход дочерних процессов |
| [Повтор WARM-16](../../experiments/README.md#warm-16) | По 20 вариантов до и после освобождения, 40 повторов без изменений, 100 ожидаемых отказов |
| python -m unittest discover -s experiments/python | 532/532 на Windows за 85,731 с |
| python experiments/python/document_checks.py и git diff --check | 196 документов и 2 489 ссылок без замечаний. Дополнительно проверены новые файлы, якоря, ID, секреты и пробелы |

## Передача

Под experiments/python добавлены grant_journal.py, grant_report.py и test_grant_journal.py, обновлён verdict_recovery.py для повторного использования проверки доказательств роли. Добавлены эта задача и docs/research/grant-journal-results.md. Обновлены experiments/README.md, docs/research/verdict-recovery-results.md, docs/research/technical-experiments.md, docs/research/dialog-005-gates.md, docs/specification/06-agent-architecture.md, PROJECT_STATUS.md и CHANGELOG.md.

Далее подготовить вариант для демостенда MQL5. Решение об архитектуре продукта остаётся открытым.
