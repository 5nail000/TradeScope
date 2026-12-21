# TASK-133 — Распределение MAE/MFE закрытых позиций

## Результат

Done · локальная проверка MVP · [HISTORY-16](../research/history-ranges-results.md) · [FR-MAE-003, FR-DQ-003](../specification/03-functional-requirements.md) · [TEST-MAE-001](../specification/20-traceability.md#test-mae-001). Из двух распределений можно открыть соответствующие позиции и проверить исходные тики.

## Границы

[HISTORY-15](../research/history-excursions-results.md), учебная история v2. Используем [ценовые экстремумы](../analytics/mae-mfe.md) и результат позиции после издержек. Риски ошибки — смешение инструментов, потеря точности на границах, подмена полной пары наблюдаемой и выбор по частичному выходу. Порог риска, денежная траектория, новые ADR и подключение к MT5 вне задачи.

## Критерии завершения

- [x] Состав всех 12 столбцов совпал с контрольной таблицей. В каждой диаграмме 12 из 14 закрытых, 8 из 10 прибыльных.
- [x] Можно проверить обе причины исключения. Ноль учитывается, пустая выборка даёт N/A. Разные источники, пункты или инструменты не смешиваются.
- [x] Выбор диапазона, причины финального выхода и возврат из карточки сохраняют финансовую сверку. У #103 виден тик предыдущего дня.
- [x] Проверены язык, тема, мобильный экран, ссылки и идентификаторы.

## Проверки

| Команда из корня | Условия и цель | Получено |
|---|---|---|
| [Оба набора Python из TASK-132](TASK-132-history-excursions.md) | Python 3.14 и .venv с NumPy, включая новый контроль по диапазонам | 163 + 10 из 173 |
| `node --test prototype/tests/*.test.cjs` и `node prototype/scripts/build.cjs --check` | Node.js 26, границы и отбор | 64 из 64, сборка совпала |
| `node prototype/tests/history-ranges-browser.cjs --preview` | Локальный Playwright через NODE_PATH, Edge без сети, 1360, 768 и 360 пикселей | Пройдено, включая +73,00 RU и +73.00 EN |
| `node prototype/tests/history-excursions-browser.cjs --preview` и семь предыдущих сценариев [TASK-131](TASK-131-history-legs.md) без флага | Регрессия карточки и исполнения | 8 из 8 |
| `python experiments/python/document_checks.py` и `git diff --check` | Локальные ссылки и ID, новые файлы проверены отдельно | Пройдено |

## Передача

- В `experiments/python/` — `history_excursions.py`, `test_history_excursions.py`, `tickmill_dashboard.py`.
- В `prototype/src/` — `analytics/history-excursions.js`, `pages/history-excursions.js`, `pages/history.js`, `styles/history.css`.
- В `prototype/tests/` — `history-excursions.test.cjs`, `history-ranges-browser.cjs`, `order-timing-browser.cjs`.
- Задача и результаты, [метод](../analytics/mae-mfe.md), [прослеживаемость](../specification/20-traceability.md), [MT5 Guide](../research/mt5-guide.md), README [прототипа](../../prototype/README.md) и [опытов](../../experiments/README.md), [статус](../../PROJECT_STATUS.md), [история](../../CHANGELOG.md).

Далее сверить денежный путь на эталоне SELL и при частичном закрытии BUY с учётом остатка и уже проведённых сумм. Приватная история и VPS не использовались.
