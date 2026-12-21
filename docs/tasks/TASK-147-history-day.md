# TASK-147 — Дневная сводка и исторический срез

## Результат

Done · локальная проверка MVP · [HISTORY-30](../research/history-day-results.md) · [FR-DASH](../specification/03-functional-requirements.md). Отдельный учебный файл сразу открывает дневную сводку. В обзоре Balance, Equity и индикатор сверки относятся к выбранному периоду. При пропуске снимка нет подстановки последних сумм.

## Границы

Для FR-DASH-001/004/005 устранить расхождение между шапкой и таблицей при смене конечной даты. Проверить обе даты, отсутствие снимка, измеренный ноль и расхождение на один цент. Только синтетическая история v2. Без торговых вызовов, подключения к MT5, приватной выгрузки и изменений ADR.

## Критерии завершения

- [x] Шапка и сверка выбрали одинаковый срез. Расхождение в цент не скрыто.
- [x] Получен прямой вход на день, сохранён предыдущий вход в открытые позиции.
- [x] Проверены русский и английский языки, переход к сверке и ширина 360, 768 и 1360 пикселей.

## Проверки

| Команда | Условия и цель | Получено |
|---|---|---|
| [Python из TASK-142](TASK-142-history-episode.md) | Python 3.14 и .venv с NumPy | 233 + 10 прошли |
| `node --test prototype/tests/*.test.cjs` и `node prototype/scripts/build.cjs --check` | Из корня, Node.js 26 | 79 из 79, сборка совпала |
| `node prototype/tests/history-day-browser.cjs --preview` и 11 сценариев [TASK-146](TASK-146-history-quality.md) без флага | Edge без сети, Playwright, 1360, 768 и 360 пикселей | 12 из 12 |
| `python experiments/python/document_checks.py` и `git diff --check` | Ссылки, ID, формат, новые файлы проверены отдельно | Пройдено |

## Передача

- В `prototype/` — `src/analytics/history-tools.js`, `tests/history-tools.test.cjs`, `src/pages/history.js`, `src/styles/history.css`, `tests/order-timing-browser.cjs` и `tests/history-day-browser.cjs`.
- Задача и результаты, [метод](../analytics/financial-model.md), [прослеживаемость](../specification/20-traceability.md), [MT5 Guide](../research/mt5-guide.md), README [прототипа](../../prototype/README.md) и [опытов](../../experiments/README.md), [статус](../../PROJECT_STATUS.md), [история](../../CHANGELOG.md).

Далее TASK-148 / HISTORY-31. Подготовить локальный подробный HTML по выбору дневной сводки с предпросмотром состава, явным предупреждением о повторном узнавании и проверкой файла без сети. Синтетика, только локальное сохранение.
