# TASK-152 — Состав проведённой суммы за период

## Результат

Done · локальная проверка MVP · [HISTORY-35](../research/history-booked-results.md) · [FR-EXEC-001](../specification/03-functional-requirements.md). Дневная сводка показывает прибыль до издержек, комиссии, свопы и сборы отдельно по выбору и счёту. Раскрытие ведёт к проводкам. Сверка отмечает пропуск или конфликт компонентов даже при совпадении общей суммы.

## Границы

По FR-EXEC-001, FR-DASH-003 и FR-DQ-002 проверить расшифровку проведённого итога до торговых строк. Сравнить выбор с полным счётом за те же даты и сохранить исходные знаки. Только синтетическая история v2. Без торговых вызовов, подключения к MT5, приватной выгрузки и изменений ADR.

## Критерии завершения

- [x] Подтверждена сверка семи проводок и отбора OPEN-BUY с полной суммой дня.
- [x] Проверены комиссия на обеих сторонах, положительный своп, отдельный компонент сбора, пропуск, конфликт и повтор ID.
- [x] Проверены раскрытие строк, переход к позиции, возврат, RU/EN и узкий экран.

## Проверки

| Команда | Условия и цель | Получено |
|---|---|---|
| [Python из TASK-142](TASK-142-history-episode.md) | Python 3.14 и .venv с NumPy | 233 + 10 прошли |
| `node --test prototype/tests/*.test.cjs` и `node prototype/scripts/build.cjs --check` | Из корня, Node.js 26 | 90 из 90, сборка совпала |
| `node prototype/tests/history-day-browser.cjs --preview` и 12 остальных сценариев [TASK-151](TASK-151-history-overlap.md) | Edge без сети, Playwright, 1360, 768 и 360 пикселей | 13 из 13 |
| `python experiments/python/document_checks.py` и `git diff --check` | Ссылки, ID, формат, новые файлы проверены отдельно | Пройдено |

## Передача

- В `prototype/` — `src/analytics/history-tools.js`, `src/pages/history.js`, `src/styles/history.css`, `tests/history-tools.test.cjs` и `tests/history-day-browser.cjs`.
- Задача и результаты, [метод](../analytics/financial-model.md), [прослеживаемость](../specification/20-traceability.md), [MT5 Guide](../research/mt5-guide.md), README [прототипа](../../prototype/README.md) и [опытов](../../experiments/README.md), [статус](../../PROJECT_STATUS.md), [история](../../CHANGELOG.md).

Далее TASK-153 / HISTORY-36. В сводке добавить переход к ордерам с первым исполнением от 500 мс. Разделить накопительные пороги и непересекающиеся диапазоны. Сверить знаменатели, граничные значения, исключения и возврат.
