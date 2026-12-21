# TASK-150 — Восстановление дневного обзора

## Результат

Done · локальная проверка MVP · [HISTORY-33](../research/history-preferences-results.md) · [FR-UI-001](../specification/03-functional-requirements.md). Учебный дневной обзор запоминает язык, тему, период, отбор, группы и порядок сравнения. Если сохранённый Magic, символ или группа недоступны, обзор скрывает суммы и предлагает явный сброс.

## Границы

По FR-UI-001, FR-DASH-001/002 и NFR-UI-001 проверить повторное открытие обзора и поведение устаревших фильтров. Сохранение только для одной учебной серии и только в браузере. Только синтетическая история v2. Без торговых вызовов, подключения к MT5, приватной выгрузки и изменений ADR.

## Критерии завершения

- [x] Смена даты учитывается в относительных периодах, произвольные даты остаются фиксированными.
- [x] Фильтры и порядок восстанавливаются после перезагрузки, неизвестный Magic не раскрывает общую сводку.
- [x] Сброс сохраняет справочник, отказ хранилища виден. Проверены RU/EN и узкий экран.

## Проверки

| Команда | Условия и цель | Получено |
|---|---|---|
| [Python из TASK-142](TASK-142-history-episode.md) | Python 3.14 и .venv с NumPy | 233 + 10 прошли |
| `node --test prototype/tests/*.test.cjs` и `node prototype/scripts/build.cjs --check` | Из корня, Node.js 26 | 87 из 87, сборка совпала |
| `node prototype/tests/history-day-browser.cjs --preview` и 12 остальных сценариев [TASK-149](TASK-149-history-summary.md) | Edge без сети, Playwright, 1360, 768 и 360 пикселей | 13 из 13 |
| `python experiments/python/document_checks.py` и `git diff --check` | Ссылки, ID, формат, новые файлы проверены отдельно | Пройдено |

## Передача

- В `prototype/` — `src/analytics/history-tools.js`, `src/pages/history.js`, `tests/history-tools.test.cjs` и `tests/history-day-browser.cjs`.
- Задача и результаты, [метод](../prototype/daily-route.md), [прослеживаемость](../specification/20-traceability.md), [MT5 Guide](../research/mt5-guide.md), README [прототипа](../../prototype/README.md) и [опытов](../../experiments/README.md), [статус](../../PROJECT_STATUS.md), [история](../../CHANGELOG.md).

Далее TASK-151 / HISTORY-34. В сравнении групп показать, какие позиции пересекаются и как их повторный учёт меняет сумму столбцов. Сверить положительный и отрицательный вклад, N/A и путь к проводкам.
