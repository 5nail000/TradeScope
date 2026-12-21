# TASK-148 — Подробный отчёт по выбору

## Результат

Done · локальная проверка MVP · [HISTORY-31](../research/history-report-results.md) · [FR-REPORT-001](../specification/03-functional-requirements.md). Дневной обзор формирует локальный HTML с псевдонимами по текущему выбору. До сохранения виден состав файла, редкие сочетания времени и суммы и известное пересечение. Сохранённая копия открывается без сети и JavaScript.

## Границы

Для UC-010, FR-REPORT-001, NFR-SEC-004/005 и NFR-OUT-001 проверить подробный профиль на выбранных учебных позициях. Достаточно сверить все байты на контрольные метки, открыть файл в изолированном профиле и проверить пропуски и неизменность после смены отбора. Без передачи третьим лицам. Только синтетическая история v2. Без торговых вызовов, подключения к MT5, приватной выгрузки и изменений ADR.

## Критерии завершения

- [x] Подтверждена проекция только выбранной позиции. Явные разрешённые поля, локальные псевдонимы и контроль дат и сумм.
- [x] Проверены предупреждение, учёт локальной подготовки, блокировка при недоступности истории и неизменность копии.
- [x] Автономное открытие без скриптов, проверка байтов и контрольных меток, выбор на RU/EN и узкий экран.

## Проверки

| Команда | Условия и цель | Получено |
|---|---|---|
| [Python из TASK-142](TASK-142-history-episode.md) | Python 3.14 и .venv с NumPy | 233 + 10 прошли |
| `node --test prototype/tests/*.test.cjs` и `node prototype/scripts/build.cjs --check` | Из корня, Node.js 26 | 82 из 82, сборка совпала |
| `node prototype/tests/history-report-browser.cjs --preview` и 12 сценариев [TASK-147](TASK-147-history-day.md) | Edge без сети, Playwright, 1360, 768 и 360 пикселей | 13 из 13 |
| `python experiments/python/document_checks.py` и `git diff --check` | Ссылки, ID, формат, новые файлы проверены отдельно | Пройдено |

## Передача

- В `experiments/python/` — `tickmill_dashboard.py`.
- В `prototype/` — `src/analytics/history-report.js`, `src/pages/history-report.js`, `src/pages/history.js`, `src/styles/history.css`, `tests/history-report.test.cjs` и `tests/history-report-browser.cjs`.
- Задача и результаты, [метод](../specification/16-security.md), [прослеживаемость](../specification/20-traceability.md), [MT5 Guide](../research/mt5-guide.md), README [прототипа](../../prototype/README.md) и [опытов](../../experiments/README.md), [статус](../../PROJECT_STATUS.md), [история](../../CHANGELOG.md).

Далее TASK-149 / HISTORY-32. Для учебного дневного обзора добавить отдельный обобщённый профиль по SHARE-01. Проверить нижнюю границу пяти операций, блокировку пересечений и отсутствие точных сумм, дат и скрытых строк в готовом файле.
