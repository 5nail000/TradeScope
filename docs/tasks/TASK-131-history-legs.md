# TASK-131 — Входы и выходы в обзоре исполнения

## Результат

Done · локальная проверка MVP · [HISTORY-14](../research/history-legs-results.md) · [FR-DASH-005, FR-LAT-006](../specification/03-functional-requirements.md). Из ежедневного обзора можно открыть интервалы отдельно по входам, выходам и ордерам без связи с позицией.

## Границы

[HISTORY-13](../research/history-overview-results.md), та же история v2. Проверены риски повторного учёта частей исполнения и отнесения отмены к чужому Magic. Нет новых источников, рабочих порогов и изменений ADR. Не использовались терминал, приватный снимок и VPS.

## Критерии завершения

- [x] Сверены независимые медианы 980 и 45 мс, общая 45 мс.
- [x] Из каждой строки открывается соответствующий фильтр. Нажатие «Без связи» открывает отмену #400. У советников отмена скрыта.
- [x] Проверены покрытия, пороги, 0 и N/A, RU/EN, обе темы и мобильный вид.

## Проверки

| Команда из корня | Условия и цель | Получено |
|---|---|---|
| `node --test prototype/tests/*.test.cjs` и `node prototype/scripts/build.cjs --check` | Сводка и регрессия | 58 из 58, сборка совпала |
| `node prototype/tests/history-overview-browser.cjs --preview` | Playwright, Edge без сети, два сохранённых HTML и v1 в памяти, 1360, 768 и 360 пикселей | Пройдено |
| [Наборы TASK-129](TASK-129-history-prices.md) | 13 наборов Python и шесть предыдущих сценариев Edge без флага | 114 из 114 и 6 из 6 |
| `python experiments/python/document_checks.py` | Ссылки и ID | Пройдено |

## Передача

- В `prototype/src/` — `analytics/history-orders.js`, `pages/history-orders.js`, `pages/history.js`, `styles/history.css`. В `prototype/tests/` — `history-orders.test.cjs`, `history-overview-browser.cjs`, `order-timing-browser.cjs`.
- Задача и результаты, [MT5 Guide](../research/mt5-guide.md), [метод](../analytics/execution-latency.md), [прослеживаемость](../specification/20-traceability.md), README [прототипа](../../prototype/README.md) и [опытов](../../experiments/README.md), [статус](../../PROJECT_STATUS.md), [история](../../CHANGELOG.md).

Путь от учебной дневной сводки до ордера, первой сделки и котировок проверен. Далее перейти к риску закрытых позиций и показу MAE/MFE в карточке истории. Начать с полных и неполных синтетических последовательностей Bid/Ask.
