# TASK-134 — Денежный путь закрытой позиции

## Результат

Done · локальная проверка MVP · [HISTORY-17](../research/history-money-results.md) · [FR-POS-002, FR-MAE-004](../specification/03-functional-requirements.md). Карточка показывает результат после каждого события, максимальный убыток от входа и падение от пика. У SELL #101 убыток 50 USD, падение 350 USD и итог +120 USD. После частичного закрытия BUY #103 пик равен 28 USD.

## Границы

До вывода денежного риска сверить [PATH-01](../research/path-results.md) и изменение объёма. При потере тика, неоднозначном порядке или неизвестной стоимости остатка скрыть зависимые показатели и сохранить проводки. Достаточно сравнения с эталоном и пересчёта по событиям до и после частичного выхода. Только учебная история. Без торговых вызовов, подключения к MT5, приватной выгрузки и изменений ADR.

## Критерии завершения

- [x] Сверены 50, 300, 350 и +120 USD для SELL, включая оба тика одной миллисекунды.
- [x] Для BUY сверены остаток, переоценка и проводки. Проверены пропуски и неизвестный курс.
- [x] График и ползунок проверены в RU/EN, обеих темах и на узком экране.

## Проверки

| Команда | Условия и цель | Получено |
|---|---|---|
| [Python из TASK-133](TASK-133-history-ranges.md) с добавлением `test_history_money test_position_path test_historical_money` к основному запуску | Python 3.14 и .venv с NumPy | 193 + 10 прошли |
| `node --test prototype/tests/*.test.cjs` и `node prototype/scripts/build.cjs --check` | Из корня, Node.js 26 | 64 из 64, сборка совпала |
| `node prototype/tests/history-money-browser.cjs --preview` и девять сценариев TASK-133 без флага | Edge без сети, Playwright, 1360, 768 и 360 пикселей | 10 из 10 |
| `python experiments/python/document_checks.py` и `git diff --check` | Ссылки, ID, формат, новые файлы проверены отдельно | Пройдено |

## Передача

- В `experiments/python/` — `history_money.py`, `test_history_money.py`, `history_excursions.py`, `tickmill_dashboard.py`.
- В `prototype/` — `src/pages/history-money.js`, `src/pages/history.js`, `src/styles/history.css`, `tests/history-money-browser.cjs`, `tests/order-timing-browser.cjs`.
- Задача и результаты, [метод](../analytics/position-lifecycle.md), [прослеживаемость](../specification/20-traceability.md), [MT5 Guide](../research/mt5-guide.md), README [прототипа](../../prototype/README.md) и [опытов](../../experiments/README.md), [статус](../../PROJECT_STATUS.md), [история](../../CHANGELOG.md).

Далее сверить длительности и удержание прибыли по PATH-01, включая одинаковые метки времени и неполное покрытие.
