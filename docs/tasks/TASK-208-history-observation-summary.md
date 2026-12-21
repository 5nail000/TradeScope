# TASK-208 · Сравнение с первым снимком

Done · Dialog 005 · HISTORY-89 · [Статус](../../PROJECT_STATUS.md) · [Результат](../research/history-observation-summary-results.md)

## Результат

Владелец видит результат с начала наблюдения и открывает поступившие исполнения после переоценок. Применим [профиль v2](../specification/14-historical-import.md).

## Границы

Только локальный архив одного источника, хранение по существующим правилам. Оба конца сравнения проходят проверку. Удержанные версии исключены. Производственная схема, терминал и профиль v1 не меняются.

## Критерии завершения

- [x] Вход остаётся доступен после трёх переоценок, пополнение не засчитано как сделка.
- [x] Сверены суммы, спорная версия, перенос свопа и поздние исполнения.
- [x] Пройдены переходы на страницах 25 и 1, RU и EN, 360 пикселей, сохранённая история.
- [x] Документация и контроль Git обновлены.

## Проверки

| Команда | Получено |
|---|---|
| Из experiments/python запущен python -m unittest test_tickmill_dashboard test_order_timing test_statement_lab test_history_lab test_history_archive test_tickmill_store test_history_projection test_revision_store test_tickmill_observer test_protocol_lab test_publication_lab test_delivery test_continuity_lab test_flow_lab test_overview_lab | Windows, 149 тестов |
| node --test prototype/tests/*.test.cjs, node prototype/scripts/build.cjs --check, python experiments/python/history_lab.py и --check | 117 тестов и обе сборки |
| python experiments/python/tickmill_dashboard.py с --orders и без, затем соответствующие --check | v2 — 327 дней, 28 332 исполнения, v1 — 326 дней, 28 322 исполнения |
| Из prototype/tests через node запущены history-observer-browser.cjs, history-v2-browser.cjs с --fixture и без, history-pair-session.cjs, history-changes-browser.cjs и history-session-browser.cjs | Пройдены сценарии Edge, исходная история, имитатор и синтетические версии |
| python experiments/python/document_checks.py, git status --short --branch, git diff --check, проверка новых файлов | Проверены ссылки, ID, пробелы и отсутствие пароля |

## Передача

В experiments/python изменены tickmill_dashboard.py и test_tickmill_observer.py. В prototype изменены README.md, src/pages/history.js, src/styles/history.css, tests/history-observer-browser.cjs и tests/history-v2-browser.cjs. Обновлены задача, отчёт, MT5 Guide, спецификация 14, PROJECT_STATUS.md, ROADMAP.md и CHANGELOG.md. Следующий шаг — проверить независимый пересчёт по [ADR-002](../architecture/adr/ADR-002-processing.md). Живой длительный сбор и производственный сервер не запускались.
