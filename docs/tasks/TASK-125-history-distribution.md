# TASK-125 — Сводка исполнения и распределение задержек

## Результат

Done · локальная проверка MVP · [HISTORY-08](../research/history-distribution-results.md) · [FR-DASH-005, FR-LAT-001–003, FR-LAT-006](../specification/03-functional-requirements.md). Владелец видит число наблюдений, распределение и исключения по каждому интервалу, выбирает диапазон и проверяет исходную позицию. Реализована описательная часть FR-LAT-006. Сравнение периодов остаётся открытым.

## Границы

Автономные синтетические профили v2 и v1. Без чтения частных выгрузок, запуска терминала, вызовов торговли и новых ADR. Основа — [профиль v2](../specification/14-historical-import.md) и [setup-fill-v1](../analytics/execution-latency.md). Риски — повторный учёт частей, потеря регистрации за границей суток, смешение знаменателей и трактовка истории как времени ответа.

## Критерии завершения

- [x] Сверены примеры нуля, N/A, неполного объёма, отмены и исполнения по другую сторону полуночи.
- [x] Число ордеров в диапазонах плюс исключения совпало с числом регистраций в отборе. Процентили и обе доли сверены с контрольной выборкой.
- [x] Выбор диапазона, переход к позиции и возврат проверены в RU/EN. Выделение связано с конкретным ордером.
- [x] Отделены ограничения метода, v1 и неизвестная принадлежность. Проверены ссылки и уникальность ID.

## Проверки

| Команда из корня | Условия | Ожидается | Получено |
|---|---|---|---|
| `python -m unittest discover -s experiments/python -p test_order_timing.py` | Python 3.14, синтетика с повторами | Без смешения профилей | 7 из 7 |
| Та же команда с `test_tickmill_dashboard.py`, `test_fill_latency.py`, `test_evidence.py`, `test_latency_lab.py`, `test_positions.py`, `test_close_by.py` по очереди | Регрессия | Проход | 62 из 62 |
| `node --test prototype/tests/*.test.cjs` | Node.js 26 | Границы, группы, владельцы, отчёты | 55 из 55 |
| `node prototype/tests/history-orders-browser.cjs --preview` | Playwright, Edge 159 без сети, 1360 и 360 пикселей | 21, 20, 1 и 23 пригодных интервала | Совпало, проверены v1, v2, RU/EN, обе темы |
| `node prototype/tests/order-timing-browser.cjs` | Учебная карточка HISTORY-07 | Три сделки, два ордера | Совпало |
| `node prototype/scripts/build.cjs --check` и `node prototype/tests/browser.cjs` | Общий модуль статистики, отдельный демонстрационный HTML | Сборка воспроизводится, регрессий нет | Пройдено, 12 вариантов экрана |
| `python experiments/python/document_checks.py` | Локальные документы | Нет ошибок | Пройдено |

## Передача

- В `experiments/python/` изменены `tickmill_dashboard.py` и `test_order_timing.py`.
- В `prototype/src/` затронуты `analytics/intervals.js`, `analytics/execution.js`, `analytics/history-orders.js`, `components/history-groups.js`, `pages/history.js`, `pages/history-orders.js`, `styles/history.css`.
- В `prototype/` изменены `scripts/build.cjs`, `dist/TradeScope-Demo.html`, `tests/history-orders.test.cjs`, `tests/history-orders-browser.cjs`, `tests/order-timing-browser.cjs`.
- Документы — эта задача, [отчёт](../research/history-distribution-results.md), [MT5 Guide](../research/mt5-guide.md), [профиль](../specification/14-historical-import.md), README [прототипа](../../prototype/README.md) и [опытов](../../experiments/README.md), [статус](../../PROJECT_STATUS.md), [журнал](../../CHANGELOG.md).

Далее проверить на отдельной учебной серии, как отличить единичный долгий ордер от сдвига медианы и как отключить сравнение при несовпадении состава. Тест на приватной истории и живой POC-003 не запускались.
