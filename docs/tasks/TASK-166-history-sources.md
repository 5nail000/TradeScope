# TASK-166 — Состояние источников в сводке дня

## Результат

Done · локальная проверка MVP · [HISTORY-49](../research/history-sources-results.md) · [FR-REL-001/002, FR-DASH-005, FR-DQ-002](../specification/03-functional-requirements.md). Девять учебных сценариев различают отсутствие сделок, закрытую сессию, нехватку котировок, отключение терминала, потерю heartbeat, недоступность API, очередь, частичное восстановление и конфликт календаря. У A и B отдельно указаны версия, сессия, подтверждение, ошибки, очередь и тики по символам. Оценка дашборда повышена на 1 п.п. за проверенную диагностику двух источников на главном экране. Серверная часть не проверялась.

## Границы

Только синтетическая история v2, [правила наблюдения](../specification/17-observability.md). Без внешних подключений, доступа к приватным снимкам и изменения ADR. Результат относится к учебной диагностике после снимка счёта. Таймеры, соединения и фоновые процессы не запускаются.

## Критерии завершения

- [x] Сверены девять состояний. При потере heartbeat у A свежесть B не меняет вывод. При недоступности API указан возраст среза, после сверки сделок виден разрыв котировок.
- [x] Сверены независимость агентов, состояние символов, доступность сохранённого среза и очереди.
- [x] Проверены RU/EN, узкий экран, локальные ссылки и уникальность ID.

## Проверки

| Команда | Условия | Получено |
|---|---|---|
| В `experiments/python` выполнить `python -m unittest test_history_lab test_history_drawdown test_history_open test_history_sources test_ops_lab.OperationsTests.test_weekend_is_per_symbol test_history_money test_audit_math test_tickmill_dashboard` | Python 3.14 | 59 из 59 |
| `node --test prototype/tests/*.test.cjs`, `node prototype/scripts/build.cjs --check` | Node.js 26 | 101 из 101, сборка совпала |
| `python experiments/python/history_lab.py` и повторно с `--check` | Синтетические данные | 6 файлов совпали |
| `node prototype/tests/history-day-browser.cjs` и аналогично lab, open, report | Edge, без сети, RU/EN | 4 из 4 |
| `python experiments/python/document_checks.py`, `git diff --check` | Новые файлы проверены отдельно | Пройдено |

## Передача

- Изменены `experiments/python/history_sources.py`, `experiments/python/test_history_sources.py`, `experiments/python/history_open.py`, `prototype/src/pages/history-quality.js`, `prototype/src/pages/history.js`, `prototype/src/styles/history.css`, `prototype/tests/history-day-browser.cjs`, `prototype/tests/history-lab-browser.cjs`.
- Задача и результаты, [метод](../specification/17-observability.md), [прослеживаемость](../specification/20-traceability.md), [MT5 Guide](../research/mt5-guide.md), README [прототипа](../../prototype/README.md) и [опытов](../../experiments/README.md), [статус](../../PROJECT_STATUS.md), [история](../../CHANGELOG.md).

Далее TASK-167 / HISTORY-50. Показать наблюдаемые SL и TP в жизни позиции. Отделить снятый уровень от отсутствия данных, изменения между снимками от точного времени модификации и причину выхода от доказательства уровня.
