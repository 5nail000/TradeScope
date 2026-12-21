# TASK-157 — Время в убытке у прибыльных позиций

## Результат

Done · локальная проверка MVP · [HISTORY-40](../research/history-loss-episodes-results.md) · [FR-POS-002, FR-MAE-003/004](../specification/03-functional-requirements.md). Рейтинг прибыльных закрытий сравнивает максимальный убыток в USD, суммарное время в убытке и самый долгий эпизод в мс. Из временных показателей открывается начало самого долгого эпизода. В карточке доступен переход к его окончанию.

## Границы

Только синтетическая история v2, метод [position-path-v1](../analytics/mae-mfe.md). Без внешних подключений, доступа к приватным снимкам и изменения ADR. Финансовый путь рассчитывается на учебных условиях LAB-2024. Порог опасного убытка не задаём.

## Критерии завершения

- [x] Подтверждено, что у SELL #101 суммарный убыток по времени 7749 мс, самый долгий эпизод 4999 мс. Переходы к его границам не меняют фильтры.
- [x] Сверены полные пути и исключения, переход к позиции и смена показателя.
- [x] Проверены RU/EN, узкий экран, локальные ссылки и уникальность ID.

## Проверки

| Команда | Условия | Получено |
|---|---|---|
| В `experiments/python` выполнить `python -m unittest test_position_path test_history_money test_history_open test_history_excursions test_historical_money test_basket_lab test_history_drawdown test_tickmill_dashboard` | Python 3.14, синтетические данные | 88 из 88 |
| `node --test prototype/tests/*.test.cjs`, `node prototype/scripts/build.cjs --check` | Node.js 26 | 95 из 95, сборка совпала |
| `node prototype/tests/history-money-browser.cjs`, аналогично для day, open, ranges | Edge без сети, Playwright, 1360, 768 и 360 пикселей | 4 из 4 |
| `python experiments/python/document_checks.py`, `git diff --check` | Новые файлы проверены отдельно | Пройдено |

## Передача

- Изменены `experiments/python/history_money.py`, `prototype/src/analytics/history-excursions.js`, `prototype/src/pages/history-money.js`, `prototype/src/pages/history.js`, `prototype/src/styles/history.css`, `prototype/tests/history-excursions.test.cjs`, `experiments/python/position_path.py`, `experiments/python/test_position_path.py`, `experiments/python/test_history_money.py`, `prototype/tests/history-money-browser.cjs`.
- Задача и результаты, [метод](../analytics/mae-mfe.md), [длительность](../analytics/underwater-analysis.md), [прослеживаемость](../specification/20-traceability.md), [MT5 Guide](../research/mt5-guide.md), README [прототипа](../../prototype/README.md) и [опытов](../../experiments/README.md), [статус](../../PROJECT_STATUS.md), [история](../../CHANGELOG.md).

Далее TASK-158 / HISTORY-41. Сравнить фактические издержки по Magic и группам с расшифровкой по проводкам. Проверить возвраты, пересечение групп, отсутствие переоценки и восстановление выбранного показателя.
