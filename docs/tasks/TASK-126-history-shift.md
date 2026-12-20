# TASK-126 — Сдвиг медианы и единичное событие

## Результат

Done · локальная проверка MVP · [HISTORY-09](../research/history-shift-results.md) · [TEST-LAT-002](../specification/20-traceability.md#test-lat-002) · [FR-LAT-006/007](../specification/03-functional-requirements.md). Владелец может сравнить фиксированные окна, открыть отдельное событие или исключённый ордер и проверить позицию. Учебная часть [shift-lab-v1](../analytics/execution-degradation.md) проверена на синтетике.

## Границы

Автономные серии v2 на основе LAT-01. Использовать время до первого исполнения из импорта и исходный детектор. Не запускать терминал и не читать приватные снимки. Не выбирать базу по результатам фильтрации, не подменять отсутствие версии совпадением Magic. Рабочие оповещения, пороги и проверка на реальных данных остаются за рамками. ADR-021 открыт.

## Критерии завершения

- [x] Сдвиг 45 → 980 мс при постоянном учебном пинге 3,2 мс подтверждён только во втором полном окне после базы. Отдельное событие 1 000 мс видно без изменения медианы.
- [x] При 19 из 20 нет Δ. Видны причина и исходный ордер. С неизвестными версией, SET и сессией нет сравнения и ложной нулевой доли.
- [x] Порядок задан до расчёта. Ответы по первым двум блокам не зависят от третьего. Фильтры распределения не меняют план.
- [x] Проверены переходы и возврат, две темы, RU/EN, телефон и компьютер, статусы и локальные ссылки.

## Проверки

| Команда из корня | Условия | Ожидается | Получено |
|---|---|---|---|
| `python -m unittest discover -s experiments/python -p test_history_shift.py` | Python 3.14, 260 синтетических входов и 260 выходов | Совпадение с LAT-01, защита от несопоставимости | 5 из 5 |
| Та же команда с `test_shift_revisions.py`, `test_latency_lab.py`, `test_order_timing.py`, `test_tickmill_dashboard.py`, `test_fill_latency.py`, `test_evidence.py`, `test_positions.py`, `test_close_by.py` по очереди | Регрессия | Проход | 80 из 80 |
| `node --test prototype/tests/*.test.cjs` и `node prototype/scripts/build.cjs --check` | Node.js 26 | Регрессия, воспроизводимость общей сборки | 55 из 55, сборка совпала |
| `node prototype/tests/history-shift-browser.cjs --preview` | Edge без сети, Playwright, 1360 и 360 пикселей | Четыре серии из сохранённого файла, без внешних запросов | Пройдено |
| `node prototype/tests/history-orders-browser.cjs` и `node prototype/tests/order-timing-browser.cjs` | Автономные v1 и v2 из предыдущих задач | Сводка и карточка сохранены | Пройдено |
| `python experiments/python/document_checks.py` | Документация | Без ошибок | Пройдено |

## Передача

- В `experiments/python/` затронуты `history_shift.py`, `test_history_shift.py`, `tickmill_dashboard.py`.
- В `prototype/` затронуты `src/pages/history-shift.js`, `src/pages/history.js`, `src/styles/history.css`, `tests/history-shift-browser.cjs` и `tests/order-timing-browser.cjs`.
- Документы — эта задача, [результаты](../research/history-shift-results.md), [MT5 Guide](../research/mt5-guide.md), [правило](../analytics/execution-degradation.md), [контрольный пример](../specification/20-traceability.md#test-lat-002), README [прототипа](../../prototype/README.md) и [опытов](../../experiments/README.md), [статус](../../PROJECT_STATUS.md), [журнал](../../CHANGELOG.md).

Следующий шаг — сопоставить регистрацию и исполнения с доступными Bid/Ask на отдельной учебной серии. Проверить возраст, отсутствие и будущее время котировки. Живой POC-003 не запускался.
