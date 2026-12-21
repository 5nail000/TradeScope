# TASK-128 — Спред в окнах задержки

## Результат

Done · локальная проверка MVP · [HISTORY-11](../research/history-spreads-results.md) · [FR-LAT-006/007, FR-EXEC-003](../specification/03-functional-requirements.md) · [TEST-LAT-002](../specification/20-traceability.md#test-lat-002). Владелец видит спред на двух границах исполнения, его изменение и покрытие. Из окна можно открыть Bid/Ask ордера или причину исключения. Используются [окна HISTORY-09](../research/history-shift-results.md) и [подбор котировок HISTORY-10](../research/history-quotes-results.md).

## Границы

Автономная синтетика v2. Главный риск — изменить вывод о задержке при исключении неполных ценовых пар. Сверяем исходную проекцию, каждый тикет и неизменность расчёта времени. Не меняем ADR, фильтры обычной истории, производственные пороги и формат снимка. Подключения к MT5, работа с приватными данными и публикация исключены.

## Критерии завершения

- [x] Во всех трёх вариантах потока сохраняются медианы 45, 980 и 980 мс, сдвиг подтверждается только во втором окне после базы.
- [x] Различаются 10 → 10 и 10 → 30 пунктов. Проверены медиана парных изменений и нулевой спред.
- [x] При 0/20 пар спред недоступен. При 18/20 расширение отмечено у 18 из 18, задержка доступна у 20 из 20. У #41 и #42 показаны разные причины.
- [x] Проверены ссылки на ордера, возврат, RU/EN, обе темы, узкий экран, прежние примеры и документация.

## Проверки

| Команда из корня | Условия | Ожидается | Получено |
|---|---|---|---|
| `python -m unittest discover -s experiments/python -p test_history_spreads.py` | Python 3.14, 60 входов, три потока, отдельные крайние случаи | Расчёты и ограничения совпадают | 7 из 7 |
| Та же команда по очереди с `test_history_quotes.py`, `test_execution_costs.py`, `test_history_shift.py`, `test_shift_revisions.py`, `test_latency_lab.py`, `test_order_timing.py`, `test_tickmill_dashboard.py`, `test_fill_latency.py`, `test_evidence.py`, `test_positions.py`, `test_close_by.py` | Регрессия | Проход | 100 из 100 |
| `node --test prototype/tests/*.test.cjs` и `node prototype/scripts/build.cjs --check` | Node.js | Регрессия и сборка | 55 из 55, сборка совпала |
| `node prototype/tests/history-spreads-browser.cjs --preview` | Playwright, Edge без сети, 1360 и 360 пикселей | Сохранённый HTML, числа и переходы | Пройдено |
| `node prototype/tests/history-quotes-browser.cjs`, `node prototype/tests/history-shift-browser.cjs`, `node prototype/tests/history-orders-browser.cjs`, `node prototype/tests/order-timing-browser.cjs` | Автономные v1 и v2 | Сохранены предыдущие сценарии | Пройдено |
| `python experiments/python/document_checks.py` | Документы и идентификаторы | Нет ошибок | Пройдено |

## Передача

- В `experiments/python/` затронуты `history_shift.py`, `history_spreads.py`, `test_history_spreads.py` и `tickmill_dashboard.py`.
- В `prototype/src/` затронуты `pages/history.js`, `pages/history-shift.js`, `pages/history-quotes.js`, `pages/history-spreads.js` и `styles/history.css`. В `prototype/tests/` затронуты `order-timing-browser.cjs` и `history-spreads-browser.cjs`.
- Документы — эта задача, [результаты](../research/history-spreads-results.md), [MT5 Guide](../research/mt5-guide.md), [метод](../analytics/execution-degradation.md), [контроль](../specification/20-traceability.md#test-lat-002), README [прототипа](../../prototype/README.md) и [опытов](../../experiments/README.md), [статус](../../PROJECT_STATUS.md), [журнал](../../CHANGELOG.md).

Далее показать по окнам движение цены выбранной стороны и отклонение первого исполнения от последней пригодной котировки. Цена запроса неизвестна. Причину задержки не устанавливаем.
