# TASK-137 — Предварительные MAE/MFE открытых позиций

## Результат

Done · локальная проверка MVP · [HISTORY-20](../research/history-open-results.md) · [FR-MAE](../specification/03-functional-requirements.md). На учебном срезе две из пяти открытых позиций имеют полные пары в пунктах. Указаны время среза, возраст последнего пригодного тика и причины неполноты. Закрытая выборка осталась 3/6.

## Границы

Для MVP проверить возможность показать текущие экстремумы без цены будущего выхода. При отсутствии надёжного покрытия показывать только наблюдения с причиной. Остановиться после проверки обеих сторон, границ и неполноты. Только синтетическая история v2. Без торговых вызовов, подключения к MT5, приватной выгрузки и изменений ADR.

## Критерии завершения

- [x] Срез включён целиком, будущий тик исключён, время последнего пригодного тика проверено.
- [x] Различаются неполная группа, неизвестный пункт и отсутствие тиков.
- [x] Проверены частичное закрытие, отдельные выборки, фильтр, RU/EN и узкий экран.

## Проверки

| Команда | Условия и цель | Получено |
|---|---|---|
| [Python из TASK-136](TASK-136-history-winners.md) с добавлением `test_history_open` | Python 3.14 и .venv с NumPy | 219 + 10 прошли |
| `node --test prototype/tests/*.test.cjs` и `node prototype/scripts/build.cjs --check` | Из корня, Node.js 26 | 64 из 64, сборка совпала |
| `node prototype/tests/history-open-browser.cjs --preview` и десять сценариев [TASK-136](TASK-136-history-winners.md) без флага | Edge без сети, Playwright, 1360, 768 и 360 пикселей | 11 из 11 |
| `python experiments/python/document_checks.py` и `git diff --check` | Ссылки, ID, формат, новые файлы проверены отдельно | Пройдено |

## Передача

- В `experiments/python/` — `history_excursions.py`, `history_open.py`, `test_history_open.py`, `tickmill_dashboard.py`.
- В `prototype/` — `src/pages/history-excursions.js`, `src/pages/history.js`, `src/styles/history.css`, `tests/order-timing-browser.cjs`, `tests/history-open-browser.cjs`.
- В [правилах](../../AGENTS.md) закреплены время шага и общая оценка MVP.
- Задача и результаты, [метод](../analytics/mae-mfe.md), [прослеживаемость](../specification/20-traceability.md), [MT5 Guide](../research/mt5-guide.md), README [прототипа](../../prototype/README.md) и [опытов](../../experiments/README.md), [статус](../../PROJECT_STATUS.md), [история](../../CHANGELOG.md).

Далее сверить плавающий результат с последней пригодной котировкой, учесть остаток после частичного выхода и своп ровно один раз.
