# TASK-130 — Исполнение в ежедневном обзоре

## Результат

Done · локальная проверка MVP · [HISTORY-13](../research/history-overview-results.md) · [FR-DASH-005, FR-LAT-006/007](../specification/03-functional-requirements.md). Из обзора доступны интервалы, выборка от секунды и переход к проверенной учебной серии.

## Границы

Автономный просмотр v2. Главные риски — разные сутки сделки и регистрации, повторный учёт пересекающихся групп и перенос скрытых фильтров. Сохраняем финансовую модель, v1 и ограничения [shift-lab-v1](../analytics/execution-degradation.md). Без подключения MT5, чтения приватной истории, изменения ADR и публикации.

## Критерии завершения

- [x] Сверены покрытие, P50, P95 и количество интервалов от секунды с распределением.
- [x] Сдвиг виден только на полной учебной серии, v1 не выдаёт ложного нуля.
- [x] Проверены выборка на полуночи, фильтры, переход к #41, возврат, RU/EN и обе темы.

## Проверки

| Команда из корня | Условия и цель | Получено |
|---|---|---|
| `node --test prototype/tests/*.test.cjs` и `node prototype/scripts/build.cjs --check` | Сводка и регрессия, Node.js | 57 из 57, сборка совпала |
| `node prototype/tests/history-overview-browser.cjs --preview` | Playwright, Edge без сети, ширина 1360, 768 и 360 пикселей | Сохранённый HTML, фильтры и переходы проверены |
| [Наборы TASK-129](TASK-129-history-prices.md) | Те же 13 наборов Python и шесть сценариев Edge без флага | 114 из 114 и 6 из 6 |
| `python experiments/python/document_checks.py` | Ссылки и ID | Пройдено |

## Передача

- В `prototype/src/` — `analytics/history-orders.js`, `pages/history-orders.js`, `pages/history.js`, `styles/history.css`. В `prototype/tests/` — `history-orders.test.cjs`, `history-overview-browser.cjs`, `order-timing-browser.cjs`.
- Задача и результаты, [MT5 Guide](../research/mt5-guide.md), [прослеживаемость](../specification/20-traceability.md), README [прототипа](../../prototype/README.md) и [опытов](../../experiments/README.md), [статус](../../PROJECT_STATUS.md), [история](../../CHANGELOG.md).

Далее отдельно показать входы и выходы с переходом к их распределениям и сверкой неизвестной операции.
