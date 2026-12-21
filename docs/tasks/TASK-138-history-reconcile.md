# TASK-138 — Сверка плавающего результата

## Результат

Done · локальная проверка MVP · [HISTORY-21](../research/history-reconcile-results.md) · [FR-MAE](../specification/03-functional-requirements.md). Из пяти открытых позиций две совпали со снимком по цене и сумме, у #305 разница +1 USD, ещё две без подтверждённого ряда тиков. Исходная оценка счёта сохранена.

## Границы

Для MVP показывать воспроизводимую сверку отдельно от учётной суммы. Достаточно проверить остаток, разницу по цене и сумме, отсутствие курса и неполное покрытие. Только синтетическая история v2. Без торговых вызовов, подключения к MT5, приватной выгрузки и изменений ADR.

## Критерии завершения

- [x] Проверены SELL и BUY, частичный выход и своп, отсутствие двойного учёта проведённых сумм.
- [x] Различаются цена, сумма и недоступный расчёт. Проверены срок контракта, отсутствие курса и конвертация на срезе.
- [x] Видны предупреждение в списке, расчёт в карточке, RU/EN и узкий экран.

## Проверки

| Команда | Условия и цель | Получено |
|---|---|---|
| [Python из TASK-137](TASK-137-history-open.md), включая пять новых проверок | Python 3.14 и .venv с NumPy | 224 + 10 прошли |
| `node --test prototype/tests/*.test.cjs` и `node prototype/scripts/build.cjs --check` | Из корня, Node.js 26 | 64 из 64, сборка совпала |
| `node prototype/tests/history-open-browser.cjs --preview` и десять сценариев [TASK-136](TASK-136-history-winners.md) без флага | Edge без сети, Playwright, 1360, 768 и 360 пикселей | 11 из 11 |
| `python experiments/python/document_checks.py` и `git diff --check` | Ссылки, ID, формат, новые файлы проверены отдельно | Пройдено |

## Передача

- В `experiments/python/` — `history_open.py` и `test_history_open.py`.
- В `prototype/` — `src/pages/history-excursions.js` и `tests/history-open-browser.cjs`.
- Задача и результаты, [метод](../analytics/mae-mfe.md), [прослеживаемость](../specification/20-traceability.md), [MT5 Guide](../research/mt5-guide.md), README [прототипа](../../prototype/README.md) и [опытов](../../experiments/README.md), [статус](../../PROJECT_STATUS.md), [история](../../CHANGELOG.md).

Далее проверить FR-DASH-003 для счёта и выбора на границах периода. Разделить проводки, конечную переоценку и её изменение, показать N/A при отсутствии начального среза.
