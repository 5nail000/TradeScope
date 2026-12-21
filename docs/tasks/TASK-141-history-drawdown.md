# TASK-141 — Наблюдаемая просадка счёта

## Результат

Done · локальная проверка MVP · [HISTORY-24](../research/history-drawdown-results.md) · [FR-DASH](../specification/03-functional-requirements.md). В отдельном учебном примере LAB-DD просадка Equity составила 430 USD по исходному ряду и 30 USD после исключения ввода и вывода. При пропуске минимума остаются наблюдаемые 400 и 20 USD. На графиках виден разрыв.

## Границы

Для FR-DASH-004 сопоставить исходную и очищенную просадки с помощью account-drawdown-v1. Достаточно проверить знаки двух движений, удаление минимума и отображение разрыва. Отдельный пример LAB-DD не влияет на итоги выбранного счёта. Только синтетическая история v2. Без торговых вызовов, подключения к MT5, приватной выгрузки и изменений ADR.

## Критерии завершения

- [x] Сверены обе просадки до и после исключения движений, наблюдаемый максимум при пропуске.
- [x] Проверены запрет неоднозначных движений, флаг неполноты и разрыв всех четырёх линий.
- [x] Доступны снимки, подписи ввода и вывода, переключение языка с сохранением пропуска и ширина 360 пикселей.

## Проверки

| Команда | Условия и цель | Получено |
|---|---|---|
| [Python из TASK-140](TASK-140-history-period-check.md) с добавлением `test_history_drawdown` | Python 3.14 и .venv с NumPy | 229 + 10 прошли |
| `node --test prototype/tests/*.test.cjs` и `node prototype/scripts/build.cjs --check` | Из корня, Node.js 26 | 68 из 68, сборка совпала |
| `node prototype/tests/history-open-browser.cjs --preview` и десять сценариев [TASK-136](TASK-136-history-winners.md) без флага | Edge без сети, Playwright, 1360, 768 и 360 пикселей | 11 из 11 |
| `python experiments/python/document_checks.py` и `git diff --check` | Ссылки, ID, формат, новые файлы проверены отдельно | Пройдено |

## Передача

- В `experiments/python/` — `history_drawdown.py`, `test_history_drawdown.py`, `history_open.py`, `tickmill_dashboard.py`.
- В `prototype/` — `src/pages/history-drawdown.js`, `src/pages/history.js`, `src/styles/history.css`, `tests/history-open-browser.cjs`.
- Задача и результаты, [метод](../analytics/financial-model.md), [прослеживаемость](../specification/20-traceability.md), [MT5 Guide](../research/mt5-guide.md), README [прототипа](../../prototype/README.md) и [опытов](../../experiments/README.md), [статус](../../PROJECT_STATUS.md), [история](../../CHANGELOG.md).

Далее TASK-142 / HISTORY-25. В LAB-DD связать величину просадки с точками пика, минимума и первого восстановления. При разрыве отмечать наблюдаемые границы и не утверждать точное время восстановления.
