# TASK-149 — Обобщённая сводка по выбору

## Результат

Done · локальная проверка MVP · [HISTORY-32](../research/history-summary-results.md) · [FR-REPORT-001](../specification/03-functional-requirements.md). Дневной обзор сохраняет отдельный HTML с диапазонами числа операций и проведённой суммы. При числе проводок меньше пяти, пересечении с известными выгрузками или повреждении журнала браузера сводка недоступна.

## Границы

Для UC-010, FR-REPORT-001 и NFR-SEC-004/005 проверить отдельный агрегированный профиль SHARE-01. По NFR-OUT-001 сверить автономный файл получателя с предпросмотром. Без отправки файлов. Только синтетическая история v2. Без торговых вызовов, подключения к MT5, приватной выгрузки и изменений ADR.

## Критерии завершения

- [x] Порог проверен по проводкам, округление суммы вниз подтверждено с обеих сторон нуля.
- [x] Пересечение и повреждение истории блокируют выдачу, в том числе при устаревшем просмотре.
- [x] Проверены равенство байтов внутри диапазонов, отсутствие точных значений и автономное открытие.

## Проверки

| Команда | Условия и цель | Получено |
|---|---|---|
| [Python из TASK-142](TASK-142-history-episode.md) | Python 3.14 и .venv с NumPy | 233 + 10 прошли |
| `node --test prototype/tests/*.test.cjs` и `node prototype/scripts/build.cjs --check` | Из корня, Node.js 26 | 85 из 85, сборка совпала |
| `node prototype/tests/history-report-browser.cjs --preview` и 12 сценариев [TASK-147](TASK-147-history-day.md) | Edge без сети, Playwright, 1360, 768 и 360 пикселей | 13 из 13 |
| `python experiments/python/document_checks.py` и `git diff --check` | Ссылки, ID, формат, новые файлы проверены отдельно | Пройдено |

## Передача

- В `prototype/` — `src/analytics/history-report.js`, `src/pages/history-report.js`, `tests/history-report.test.cjs` и `tests/history-report-browser.cjs`.
- Задача и результаты, [метод](../specification/16-security.md), [прослеживаемость](../specification/20-traceability.md), [MT5 Guide](../research/mt5-guide.md), README [прототипа](../../prototype/README.md) и [опытов](../../experiments/README.md), [статус](../../PROJECT_STATUS.md), [история](../../CHANGELOG.md).

Далее TASK-150 / HISTORY-33. В учебной дневной сводке сохранять язык, тему, период, отбор и порядок сравнения при перезагрузке. Проверить смену дня, сброс и устаревший Magic без молчаливого расширения выбора.
