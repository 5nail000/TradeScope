# TASK-135 — Время в убытке и удержание прибыли

## Результат

Done · локальная проверка MVP · [HISTORY-18](../research/history-capture-results.md) · [MET-MAE-005–008](../analytics/metric-catalog.md). Для SELL #101 на полном пути убыток длился 7 749 из 10 001 мс, зарегистрированы два восстановления. На закрытии удержано 40% пика. Из карточки можно перейти к минимуму, пику и первому восстановлению.

## Границы

На [денежном пути](../research/history-money-results.md) важно разделить длительность убытка, время ниже пика и долю прибыли на закрытии. При неопределённом порядке или неполном покрытии не выводить зависимые показатели. Для проверки достаточно восстановить [PATH-01](../research/path-results.md) и сверить нулевой и отрицательный итоги, отсутствие пика и разрыв. Только учебная история. Без торговых вызовов, подключения к MT5, приватной выгрузки и изменений ADR.

## Критерии завершения

- [x] Сумма длительностей равна времени позиции. Два тика одной миллисекунды различимы.
- [x] Разделены ноль, отрицательное удержание и отсутствие пика. Пропуски не дают полного результата.
- [x] Проверены переходы к событиям, RU/EN, обе темы и мобильный вид.

## Проверки

| Команда | Условия и цель | Получено |
|---|---|---|
| [Python из TASK-134](TASK-134-history-money.md) с добавлением `test_basket_lab` | Python 3.14 и .venv с NumPy, включая потребителей общей функции | 210 + 10 прошли |
| `node --test prototype/tests/*.test.cjs` и `node prototype/scripts/build.cjs --check` | Из корня, Node.js 26 | 64 из 64, сборка совпала |
| `node prototype/tests/history-money-browser.cjs --preview` | Edge без сети, Playwright, 1360, 768 и 360 пикселей | Сценарий HISTORY-17/18 пройден |
| `python experiments/python/document_checks.py` и `git diff --check` | Ссылки, ID, формат, новые файлы проверены отдельно | Пройдено |

## Передача

- В `experiments/python/` — `position_path.py`, `history_money.py`, `test_history_money.py`.
- В `prototype/` — `src/pages/history-money.js`, `src/styles/history.css`, `tests/history-money-browser.cjs`.
- [Удержание прибыли](../analytics/profit-capture.md).
- Задача и результаты, [метод](../analytics/underwater-analysis.md), [прослеживаемость](../specification/20-traceability.md), [MT5 Guide](../research/mt5-guide.md), README [прототипа](../../prototype/README.md) и [опытов](../../experiments/README.md), [статус](../../PROJECT_STATUS.md), [история](../../CHANGELOG.md).

Далее выделить прибыльные позиции по максимальному денежному убытку от входа. Указать покрытие и причины исключения. Из списка перейти к худшей точке без автоматического порога риска.
