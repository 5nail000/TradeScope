# TASK-167 — Уровни SL и TP в истории позиции

## Результат

Done · локальная проверка MVP · [HISTORY-50](../research/history-levels-results.md) · [FR-POS-001/002, FR-EXEC-002](../specification/03-functional-requirements.md). У позиций #103 и #302 снимки SL и TP показаны по времени вместе со сделками и остатком после частичного выхода. Уровень без данных помечен N/A. Явно нулевое поле означает отсутствие уровня. Из истории наблюдений можно перейти к исполнению.

## Границы

Только синтетическая история v2, метод [position-path-v1](../analytics/position-lifecycle.md). Без внешних подключений, доступа к приватным снимкам и изменения ADR. Учебные снимки уровня относятся к одной позиции с одним входом. Порядок одновременных событий без дополнительных сведений не устанавливается.

## Критерии завершения

- [x] У #103 факт выхода по TP не превращается в точный уровень. У #302 явное отсутствие TP отличено от пропуска. Переход к частичному выходу сохраняет остаток 0,6 лота.
- [x] Проверены частичный выход, остаток, переход к сделке, разрыв, конфликт и отсутствие подтверждённой цены.
- [x] Проверены RU/EN, узкий экран, локальные ссылки и уникальность ID.

## Проверки

| Команда | Условия | Получено |
|---|---|---|
| В `experiments/python` выполнить `python -m unittest test_history_lab test_history_levels test_history_drawdown test_history_open test_history_sources test_ops_lab.OperationsTests.test_weekend_is_per_symbol test_history_money test_audit_math test_tickmill_dashboard` | Python 3.14 | 62 из 62 |
| `node --test prototype/tests/*.test.cjs`, `node prototype/scripts/build.cjs --check` | Node.js 26 | 101 из 101, сборка совпала |
| `python experiments/python/history_lab.py` и повторно с `--check` | Учебные страницы | 6 файлов совпали |
| `node prototype/tests/history-day-browser.cjs` и аналогично lab, open, report | Edge, RU/EN, без сети | 4 из 4 |
| `python experiments/python/document_checks.py`, `git diff --check` | Новые файлы проверены отдельно | Пройдено |

## Передача

- Изменены `experiments/python/history_levels.py`, `experiments/python/test_history_levels.py`, `experiments/python/history_open.py`, `prototype/src/pages/history-excursions.js`, `prototype/src/pages/history.js`, `prototype/src/styles/history.css`, `prototype/tests/history-day-browser.cjs`, `prototype/tests/history-open-browser.cjs`.
- Задача и результаты, [метод](../analytics/position-lifecycle.md), [прослеживаемость](../specification/20-traceability.md), [MT5 Guide](../research/mt5-guide.md), README [прототипа](../../prototype/README.md) и [опытов](../../experiments/README.md), [статус](../../PROJECT_STATUS.md), [история](../../CHANGELOG.md).

Далее TASK-168 / HISTORY-51. Связать сделки дневной сводки с исполнимой стороной предшествующей котировки. Сверить источник, время, спред и знак отклонения. При пропусках и неоднозначном порядке сохранить цену исполнения без подстановки опоры.
