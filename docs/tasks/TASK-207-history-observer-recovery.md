# TASK-207 · Ожидание восстановления связи с H

Done · Dialog 005 · HISTORY-88 · [Статус](../../PROJECT_STATUS.md) · [Результат](../research/history-observer-recovery-results.md)

## Результат

Владелец может [запустить сбор и просмотр](../../experiments/README.md#history-88) вместе и продолжить чтение при восстановлении соединения в том же сеансе. Требования [профиля v2](../specification/14-historical-import.md). Решения по [ADR-004](../architecture/adr/ADR-004-storage.md) не меняются.

## Границы

Локальная лаборатория H, сохранённая история и отдельный имитатор. Владелец указал хранить тестовый пароль открытым текстом локально вне Git. Риск чтения файла ограничивается правами Windows. Доступ к терминалу и торговые операции для проверки не использовались.

## Критерии завершения

- [x] Обрыв после успешного чтения сохраняет снимок и виден в обоих языках интерфейса.
- [x] Прерванная пара отбрасывается, поступления в перерыве восстановлены без повторных начислений на имитаторе.
- [x] Неподтверждённый источник и смена прав останавливают сбор.
- [x] Локальная запись читается сборщиком, исключена из Git и не передаётся просмотрщику.
- [x] Сверены документация, ссылки, ID и результаты.

## Проверки

| Команда | Получено |
|---|---|
| Из experiments/python запущен python -m unittest test_tickmill_dashboard test_order_timing test_statement_lab test_history_lab test_history_archive test_tickmill_store test_history_projection test_revision_store test_tickmill_observer test_protocol_lab test_publication_lab test_delivery test_continuity_lab test_flow_lab test_overview_lab | Windows, 147 тестов |
| node --test prototype/tests/*.test.cjs, node prototype/scripts/build.cjs --check, python experiments/python/history_lab.py --check | 117 тестов и обе проверки сборки |
| python experiments/python/tickmill_dashboard.py --orders --recent 3 и --orders --check | Архивные данные и HTML согласованы |
| Из prototype/tests через node запущены history-observer-browser.cjs, history-v2-browser.cjs, history-pair-session.cjs | Edge, имитация перерыва и отдельная проверка архива |
| experiments/watch-tickmill.cmd с пустым TEMP | Отказ до запуска терминала. Совместный запуск с живым H не проверялся |
| python experiments/python/document_checks.py, git status --short --branch, git diff --check, проверка новых файлов | Ссылки, ID, пробелы, исключение пароля |

## Передача

В experiments изменены README.md, capture-tickmill.cmd, watch-tickmill.cmd, python/demo.py, python/tickmill_capture.py, python/tickmill_secret.py, python/tickmill_session.py, python/test_tickmill_observer.py и web/tickmill-session.html. В prototype/tests изменён history-observer-browser.cjs. Обновлены задача и отчёт, предыдущий отчёт HISTORY-74, MT5 Guide, спецификация 14, PROJECT_CONTEXT.md, PROJECT_STATUS.md, ROADMAP.md, CHANGELOG.md. Следующий шаг — доступ к добавленным исполнениям после нескольких переоценок. Длительную проверку на H провести при доступном соединении.
