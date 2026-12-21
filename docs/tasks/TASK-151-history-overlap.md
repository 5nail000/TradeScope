# TASK-151 — Расшифровка пересечений групп

## Результат

Done · локальная проверка MVP · [HISTORY-34](../research/history-overlap-results.md) · [FR-DASH-002](../specification/03-functional-requirements.md). Дневной обзор показывает сумму столбцов, повторно учтённую часть со знаком и итог уникального выбора. Можно раскрыть общие позиции, увидеть группы и перейти к проводкам.

## Границы

По FR-DASH-002/003 и FR-DQ-001/002 сверить пересекающиеся группы по уникальным позициям и знаку повторов. Использовать текущую метрику и даты входа. Без изменения правил расчёта вклада. Только синтетическая история v2. Без торговых вызовов, подключения к MT5, приватной выгрузки и изменений ADR.

## Критерии завершения

- [x] Сумма столбцов за вычетом повторов совпадает с независимым итогом в примерах по обеим метрикам.
- [x] Проверены тройное включение убытка, смена порядка групп, ноль и отсутствие оценки.
- [x] Группы и проводка доступны из раскрытия, сверены возврат, RU/EN и узкий экран.

## Проверки

| Команда | Условия и цель | Получено |
|---|---|---|
| [Python из TASK-142](TASK-142-history-episode.md) | Python 3.14 и .venv с NumPy | 233 + 10 прошли |
| `node --test prototype/tests/*.test.cjs` и `node prototype/scripts/build.cjs --check` | Из корня, Node.js 26 | 88 из 88, сборка совпала |
| `node prototype/tests/history-open-browser.cjs --preview` и 12 остальных сценариев [TASK-150](TASK-150-history-preferences.md) | Edge без сети, Playwright, 1360, 768 и 360 пикселей | 13 из 13 |
| `python experiments/python/document_checks.py` и `git diff --check` | Ссылки, ID, формат, новые файлы проверены отдельно | Пройдено |

## Передача

- В `prototype/` — `src/analytics/history-tools.js`, `src/pages/history.js`, `src/styles/history.css`, `tests/history-tools.test.cjs` и `tests/history-open-browser.cjs`.
- Задача и результаты, [метод](../analytics/financial-model.md), [прослеживаемость](../specification/20-traceability.md), [MT5 Guide](../research/mt5-guide.md), README [прототипа](../../prototype/README.md) и [опытов](../../experiments/README.md), [статус](../../PROJECT_STATUS.md), [история](../../CHANGELOG.md).

Далее TASK-152 / HISTORY-35. Раскрыть проведённый результат за период по прибыли, комиссиям, свопам и сборам для выбора и счёта. Проверить знаки, вход и выход, отсутствие повторного вычитания и переход к исходным проводкам.
