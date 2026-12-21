# TASK-142 — Восстановление после просадки счёта

## Результат

Done · локальная проверка MVP · [HISTORY-25](../research/history-episode-results.md) · [FR-DASH](../specification/03-functional-requirements.md). В LAB-DD каждая ненулевая просадка ведёт к пику, минимуму и наблюдаемому возврату. По Equity без внешних движений падение на 30 USD сменилось возвратом за 10 мс от минимума. При неполном покрытии длительность недоступна.

## Границы

Для FR-DASH-004/005 и MET-DASH-005 дать владельцу возможность сверить просадку по исходным снимкам. Проверить четыре денежных ряда, повторные вершины, неполное покрытие и незавершённое восстановление. Только синтетическая история v2. Без торговых вызовов, подключения к MT5, приватной выгрузки и изменений ADR.

## Критерии завершения

- [x] Подтверждены отдельные точки четырёх рядов и длительность 10 мс на полном учебном пути.
- [x] Проверены равные уровни, нулевое снижение, отсутствующий возврат и пропуск до наблюдаемого возврата.
- [x] Доступен переход к снимку с исходной и очищенной суммами на обоих языках.

## Проверки

| Команда | Условия и цель | Получено |
|---|---|---|
| [Python из TASK-141](TASK-141-history-drawdown.md) с четырьмя новыми тестами | Python 3.14 и .venv с NumPy | 233 + 10 прошли |
| `node --test prototype/tests/*.test.cjs` и `node prototype/scripts/build.cjs --check` | Из корня, Node.js 26 | 68 из 68, сборка совпала |
| `node prototype/tests/history-open-browser.cjs --preview` и десять сценариев [TASK-136](TASK-136-history-winners.md) без флага | Edge без сети, Playwright, 1360, 768 и 360 пикселей | 11 из 11 |
| `python experiments/python/document_checks.py` и `git diff --check` | Ссылки, ID, формат, новые файлы проверены отдельно | Пройдено |

## Передача

- В `experiments/python/` — `history_drawdown.py`, `test_history_drawdown.py`.
- В `prototype/` — `src/pages/history-drawdown.js`, `src/pages/history.js`, `src/styles/history.css`, `tests/history-open-browser.cjs`.
- Задача и результаты, [метод](../analytics/financial-model.md), [прослеживаемость](../specification/20-traceability.md), [MT5 Guide](../research/mt5-guide.md), README [прототипа](../../prototype/README.md) и [опытов](../../experiments/README.md), [статус](../../PROJECT_STATUS.md), [история](../../CHANGELOG.md).

Далее TASK-143 / HISTORY-26. В ежедневном обзоре показать убыточные открытые позиции и качество котировок на срезе. Дать переход к позиции с сохранением выбора и отделить текущий срез от прошлых дат.
