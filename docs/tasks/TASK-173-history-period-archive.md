# TASK-173 — Сверка архива за два дня

## Результат

Done · [приоритет рабочей версии](../../ROADMAP.md) · [HISTORY-56](../research/history-period-archive-results.md) · [TEST-DASH-001](../specification/20-traceability.md#test-dash-001). FR-DASH-003/004. Владелец видит состав проводок и пополнение отдельно за каждый доступный период.

## Границы

Две редакции учебного счёта. Отдельный срез с полуночи первого дня, с полуночи второго и за оба дня вместе. Только исходное внешнее движение без исправлений. Нет доступа к MT5, VPS, реальным данным или изменения ADR.

## Критерии завершения

- [x] 12 и 7 торговых строк дают 19. Пополнение 100 USD проверено по сумме и времени вне торгового результата.
- [x] При отсутствии начала вклад и расхождение недоступны, проводки и конечные оценки сохранены.
- [x] Проверены подмена времени, количества и суммы пополнения, обе редакции страницы, RU/EN, узкий экран.
- [x] Проверены локальные ссылки, новые ID и состав файлов.

## Проверки

| Команда | Условия и результат |
|---|---|
| Из `experiments/python` выполнить `python -m unittest test_history_archive test_history_lab test_history_open test_archive_lab test_overview_lab test_tickmill_dashboard test_history_projection test_statement_lab` | Python 3.14, 66 из 66 |
| `node --test prototype/tests/*.test.cjs` и `node prototype/scripts/build.cjs --check` | Node.js 26, 104 из 104, сборка совпала |
| `python experiments/python/history_lab.py` и повторно с `--check` | Семь файлов совпали |
| `node prototype/tests/history-lab-browser.cjs` и аналогично day, assignments, revision-reports | Edge без сети с Playwright через NODE_PATH, 4 из 4, включая 8 HTML получателя |
| `python experiments/python/document_checks.py` и `git diff --check` | Пройдены, новые файлы проверены отдельно |

## Передача

Изменены `experiments/python/history_archive.py`, `experiments/python/test_history_archive.py`, `prototype/src/pages/history.js`, `prototype/src/styles/history.css` и `prototype/tests/history-lab-browser.cjs`. Документы — задача, [результаты](../research/history-period-archive-results.md), [модель](../analytics/financial-model.md), [прослеживаемость](../specification/20-traceability.md), [MT5 Guide](../research/mt5-guide.md), README [опытов](../../experiments/README.md) и [прототипа](../../prototype/README.md), [статус](../../PROJECT_STATUS.md), [история](../../CHANGELOG.md).

Далее TASK-174 / HISTORY-57. Из архивной проводки открыть состояние позиции на конец выбранного дня. Для #103 отделить остаток 0,6 лота и оценку +6 USD на 1 января от окончательного выхода 2 января. Полный путь открывать отдельно. Только синтетика.
