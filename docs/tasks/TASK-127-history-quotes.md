# TASK-127 — Котировки перед регистрацией и исполнениями

## Результат

Done · локальная проверка MVP · [HISTORY-10](../research/history-quotes-results.md) · [FR-EXEC-002/003](../specification/03-functional-requirements.md) · [TEST-EXEC-001](../specification/20-traceability.md#test-exec-001). Владелец видит источник, возраст и спред каждой пары, цену исполнения и доступность сравнения в карточке ордера. Использованы [tca-side-v1](../analytics/transaction-costs.md) и [vwap-v1](../analytics/execution-quality.md).

## Границы

Автономный синтетический профиль v2. Для обычной истории без потока котировок учебные пары не подключаются. Проверяем риск подстановки будущей или устаревшей цены, пропуска части объёма и повторного вычитания издержек. Вне задачи получение настоящих тиков, подбор рабочего порога, торговые вызовы, изменение ADR и публикация.

## Критерии завершения

- [x] У BUY показана Ask, у закрывающей SELL — Bid. Две части выхода #21 дают VWAP 100,116, движение +0,068 и отклонение +0,016 в цене.
- [x] Сверены возраст 10 и 11 мс, одинаковая метка, отсутствие данных, недопустимая пара, разрыв, поздняя котировка и нулевой спред. Непригодная цена не подменяется нулём.
- [x] Проведённые суммы, открытый остаток, баланс и исходные времена совпали. При отмене остатка VWAP считается только по исполненным лотам.
- [x] Проверены автономная страница, переход в позицию и возврат, RU/EN, обе темы, узкий экран, прежние примеры и ссылки.

## Проверки

| Команда из корня | Условия | Ожидается | Получено |
|---|---|---|---|
| `python -m unittest discover -s experiments/python -p test_history_quotes.py` | Python 3.14, 5 ордеров, 7 исполнений | Цены и причины совпадают, проводки сохранены | 8 из 8 |
| Та же команда с `test_execution_costs.py`, `test_cost_report.py`, `test_history_shift.py`, `test_shift_revisions.py`, `test_latency_lab.py`, `test_order_timing.py`, `test_tickmill_dashboard.py`, `test_fill_latency.py`, `test_evidence.py`, `test_positions.py`, `test_close_by.py` по очереди | Регрессия | Проход | 98 из 98 |
| `node --test prototype/tests/*.test.cjs` и `node prototype/scripts/build.cjs --check` | Node.js | Регрессия и сборка | 55 из 55, сборка совпала |
| `node prototype/tests/history-quotes-browser.cjs --preview` | Playwright, Edge без сети, 1360 и 360 пикселей | Сохранённый HTML, численные значения, состояния, детализация | Пройдено |
| `node prototype/tests/history-shift-browser.cjs`, `node prototype/tests/history-orders-browser.cjs`, `node prototype/tests/order-timing-browser.cjs` | Автономные v1 и v2 | Сохранены предыдущие сценарии | Пройдено |
| `python experiments/python/document_checks.py` | Локальные документы | Нет ошибок | Пройдено |

## Передача

- В `experiments/python/` затронуты `history_quotes.py`, `test_history_quotes.py` и `tickmill_dashboard.py`.
- В `prototype/` затронуты `src/pages/history-quotes.js`, `src/pages/history.js`, `src/styles/history.css`, `tests/history-quotes-browser.cjs` и `tests/order-timing-browser.cjs`.
- Документы — эта задача, [результаты](../research/history-quotes-results.md), [MT5 Guide](../research/mt5-guide.md), [метод](../analytics/transaction-costs.md), [контрольный пример](../specification/20-traceability.md#test-exec-001), README [прототипа](../../prototype/README.md) и [опытов](../../experiments/README.md), [статус](../../PROJECT_STATUS.md), [журнал](../../CHANGELOG.md).

Далее сопоставить спред до регистрации и перед первым исполнением в фиксированных окнах замедления. Указывать покрытие пар и сохранять исходную выборку времени. MT5, живой POC-003 и приватные снимки не использовались.
