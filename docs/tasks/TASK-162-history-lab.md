# TASK-162 — Автономный каталог учебных примеров

## Результат

Done · локальная проверка MVP · [HISTORY-45](../research/history-lab-results.md) · [FR-DEMO-001/002, FR-DASH-002](../specification/03-functional-requirements.md). Из одного локального меню открываются сводка дня, риск прибыльных позиций, задержки исполнения и пробой уровня. Пять HTML-файлов работают без сети. При возврате в каталог сохраняются выбранные язык и тема.

## Границы

Только синтетическая история v2, [маршрут прототипа](../prototype/daily-route.md). Без внешних подключений, доступа к приватным снимкам и изменения ADR. Четыре независимых сценария. Объединять их показатели в один счёт нельзя.

## Критерии завершения

- [x] Из локального меню пройдены четыре маршрута к синтетическим данным и обратно с сохранением языка и темы. Совпали числа на исходном выборе.
- [x] Проверены возврат в каталог, язык, тема, воспроизводимость сборки и отказ от модели без признака синтетики.
- [x] Проверены RU/EN, узкий экран, локальные ссылки и уникальность ID.

## Проверки

| Команда | Условия | Получено |
|---|---|---|
| `python experiments/python/history_lab.py` и повторно с `--check` | Python 3.14 | Пять файлов совпали |
| В `experiments/python` выполнить `python -m unittest test_history_lab test_history_drawdown test_history_open test_history_stops test_history_money test_history_prices test_tickmill_dashboard` | Синтетические модели | 54 из 54 |
| `node --test prototype/tests/*.test.cjs`, `node prototype/scripts/build.cjs --check` | Node.js 26 | 98 из 98, сборка совпала |
| `node prototype/tests/history-lab-browser.cjs` | Локальные Edge и Playwright, без сети, RU/EN, обе темы | 12 переходов и возвратов |
| `python experiments/python/document_checks.py`, `git diff --check` | Новые файлы проверены отдельно | Пройдено |

## Передача

- Изменены `experiments/python/history_lab.py`, `experiments/python/test_history_lab.py`, `prototype/src/pages/history-lab.html`, `prototype/src/pages/history.js`, `prototype/src/styles/history.css`, `prototype/tests/history-lab-browser.cjs`.
- Задача и результаты, [маршрут](../prototype/daily-route.md), [прослеживаемость](../specification/20-traceability.md), [MT5 Guide](../research/mt5-guide.md), README [прототипа](../../prototype/README.md) и [опытов](../../experiments/README.md), [статус](../../PROJECT_STATUS.md), [история](../../CHANGELOG.md).

Далее TASK-163 / HISTORY-46. Сравнить периоды исполнения в одной группе ордеров. Показать покрытие, квантили и доли по обоим порогам, дать переход к исходным ордерам и объяснить ограничения сравнения.
