# TASK-170 — Сверка автономной сводки с архивом сделок

## Результат

Done · [приоритет рабочей версии](../../ROADMAP.md) · [HISTORY-53](../research/history-archive-results.md) · [TEST-DASH-001](../specification/20-traceability.md#test-dash-001). Владелец может сопоставить вклад по счёту с проверенным срезом и открыть версию проводки в дневной сводке.

## Границы

Один учебный счёт LAB, два чтения встроенной истории v2, отдельный синтетический регистр и две оценки позиций. Использованы [CHECK-02](../research/archive-results.md) и [OVERVIEW-01](../research/overview-results.md). Сверка действует на текущий день до среза. Проверка на уровне счёта не подтверждает принадлежность сделок к группам. Без изменений ADR, MT5, VPS, приватных снимков и производственной БД.

## Критерии завершения

- [x] Совпали семь проводок, вклад +7,50 USD и повторная сборка с дублем.
- [x] При смене контрольной версии проведённая сумма и вклад недоступны до сверки. Пропуск нулевой строки блокирует выпуск.
- [x] После исправления комиссии #13020 воспроизводятся +7,50 и +7,25 USD из разных срезов SQLite. Несогласованная страница отклонена.
- [x] Проверены RU/EN, фильтр, смена дня, мобильная ширина, локальные ссылки, новые ID и состав изменений.

## Проверки

| Команда | Условия и результат |
|---|---|
| В `experiments/python` выполнить `python -m unittest test_history_archive test_history_lab test_history_open test_archive_lab test_overview_lab test_tickmill_dashboard test_history_projection test_statement_lab` | Python 3.14, 60 из 60 |
| `node --test prototype/tests/*.test.cjs` и `node prototype/scripts/build.cjs --check` | Node.js 26, 104 из 104, сборка совпала |
| `python experiments/python/history_lab.py` и повторно с `--check` | Все шесть файлов совпали побайтно |
| `node prototype/tests/history-lab-browser.cjs` и аналогично day, assignments, report | Локальный Playwright через NODE_PATH, Edge без сети, 4 из 4. Каталог проверен при 1360, 768 и 360 px |
| `python experiments/python/document_checks.py` и `git diff --check` | Пройдены, новые файлы проверены отдельно |

## Передача

- Код в `experiments/python` — `history_archive.py`, `history_lab.py`, `tickmill_dashboard.py` и `test_history_archive.py`.
- Интерфейс и тест в `prototype` — `src/pages/history.js` и `tests/history-lab-browser.cjs`.
- Документы — эта задача, [результаты](../research/history-archive-results.md), [MT5 Guide](../research/mt5-guide.md), [прослеживаемость](../specification/20-traceability.md), README [опытов](../../experiments/README.md) и [прототипа](../../prototype/README.md), [статус](../../PROJECT_STATUS.md), [история](../../CHANGELOG.md).

Далее TASK-171 / HISTORY-54. Собрать исправленный учебный день с отдельными контрольными снимками Balance и Equity. Сравнить обе редакции до проводки #13020 и проверить, что при устаревших снимках новая сводка не выпускается. Только синтетика.
