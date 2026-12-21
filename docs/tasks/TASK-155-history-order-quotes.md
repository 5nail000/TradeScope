# TASK-155 — Котировки в списке задержек

## Результат

Done · локальная проверка MVP · [HISTORY-38](../research/history-order-quotes-results.md) · [FR-DASH-005, FR-LAT-006/007](../specification/03-functional-requirements.md). Для учебной серии в списке до первого исполнения показаны спред на двух границах, отклонение от цены до регистрации и покрытие котировок. В карточке открывается разбор выбранного ордера из его окна.

## Границы

Только синтетическая история v2, метод [setup-fill-v1](../analytics/execution-latency.md). Без внешних подключений, доступа к приватным снимкам и изменения ADR. Проверяем описательные показатели. Правило устойчивого сдвига не меняется.

## Критерии завершения

- [x] Подтверждены разные компоненты цены у #21 и #41 при 980 мс до первой сделки. При пропусках покрытие котировок 18/40 без изменения списка.
- [x] Сверены знаменатели и исключения, переход к ордерам и возврат в обзор.
- [x] Проверены RU/EN, узкий экран, локальные ссылки и уникальность ID.

## Проверки

| Команда | Условия | Получено |
|---|---|---|
| `node --test prototype/tests/*.test.cjs`, `node prototype/scripts/build.cjs --check` | Node.js 26 | 93 из 93, сборка совпала |
| `node prototype/tests/history-overview-browser.cjs`, аналогично для prices, spreads, quotes, shift, orders | Edge без сети, Playwright, RU/EN, 1360, 768 и 360 пикселей | 6 из 6 |
| Python | Модели пересобраны из синтетики в сценариях Edge, код Python без изменений | Полный набор повторно не запускался |
| `python experiments/python/document_checks.py`, `git diff --check` | Новые файлы проверены отдельно | Пройдено |

## Передача

- В `prototype/` изменены `src/analytics/history-orders.js`, `src/pages/history-orders.js`, `src/pages/history.js`, `src/pages/history-spreads.js`, `src/styles/history.css`, `tests/history-orders.test.cjs` и `tests/history-overview-browser.cjs`.
- Задача и результаты, [метод](../analytics/execution-latency.md), [прослеживаемость](../specification/20-traceability.md), [MT5 Guide](../research/mt5-guide.md), README [прототипа](../../prototype/README.md) и [опытов](../../experiments/README.md), [статус](../../PROJECT_STATUS.md), [история](../../CHANGELOG.md).

Далее TASK-156 / HISTORY-39. Показать в обзоре риск прибыльных закрытий за период с переходом к минимуму позиции. Разделить чистый итог всей жизни и проводки периода, сохранить недоступные денежные пути.
