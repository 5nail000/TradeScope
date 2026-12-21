# TASK-156 — Риск прибыльных закрытий в обзоре

## Результат

Done · локальная проверка MVP · [HISTORY-39](../research/history-winner-overview-results.md) · [FR-DASH-005, FR-MAE-003/004](../specification/03-functional-requirements.md). Обзор показывает покрытие денежных путей и позицию с наибольшим убытком от входа среди измеренных прибыльных закрытий. Видны её проводки за период и чистый итог за всю жизнь. Доступны минимум и список всех прибыльных позиций.

## Границы

Только синтетическая история v2, метод [position-path-v1](../analytics/mae-mfe.md). Без внешних подключений, доступа к приватным снимкам и изменения ADR. Финансовый путь рассчитывается на учебных условиях LAB-2024. Порог опасного убытка не задаём.

## Критерии завершения

- [x] Проверен переход из обзора 2 января к минимуму BUY #103 до полуночи. При +12,00 за день полный итог +16,00 USD. У #102 пропуск отделён от нулевого убытка.
- [x] Сверены полные пути и исключения, переход к позиции и возврат.
- [x] Проверены RU/EN, узкий экран, локальные ссылки и уникальность ID.

## Проверки

| Команда | Условия | Получено |
|---|---|---|
| В `experiments/python` выполнить `python -m unittest test_history_open test_history_money test_history_excursions test_position_path test_historical_money test_history_drawdown test_tickmill_dashboard` | Python 3.14, синтетические данные | 73 из 73 |
| `node --test prototype/tests/*.test.cjs`, `node prototype/scripts/build.cjs --check` | Node.js 26 | 94 из 94, сборка совпала |
| `node prototype/tests/history-day-browser.cjs`, аналогично для money, open, report, excursions, ranges | Edge без сети, Playwright, 1360, 768 и 360 пикселей | 6 из 6 |
| `python experiments/python/document_checks.py`, `git diff --check` | Новые файлы проверены отдельно | Пройдено |

## Передача

- Изменены `experiments/python/history_money.py`, `experiments/python/history_open.py`, `experiments/python/test_history_open.py`, `prototype/src/analytics/history-excursions.js`, `prototype/src/pages/history-money.js`, `prototype/src/pages/history.js`, `prototype/src/styles/history.css`, `prototype/tests/history-day-browser.cjs`, `prototype/tests/history-excursions.test.cjs`.
- Задача и результаты, [метод](../analytics/mae-mfe.md), [прослеживаемость](../specification/20-traceability.md), [MT5 Guide](../research/mt5-guide.md), README [прототипа](../../prototype/README.md) и [опытов](../../experiments/README.md), [статус](../../PROJECT_STATUS.md), [история](../../CHANGELOG.md).

Далее TASK-157 / HISTORY-40. Добавить сравнение времени в убытке среди прибыльных закрытий и переход к самому долгому эпизоду. Проверить повторные убытки, ноль и неполные пути.
