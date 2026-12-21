# TASK-184 · Изменения между выгрузками

Done · Dialog 005 · [HISTORY-67](../research/history-changes-results.md) · [TEST-DASH-001](../specification/20-traceability.md#test-dash-001)

## Результат и границы

Новые проводки привязанного источника попадают в сводку. Изменение или исчезновение прежнего тикета оставляет последний согласованный снимок с предупреждением и разницей по дням.

В новом сборщике v2 псевдоним источника зависит от пары сервер и проверенный логин и хранится в выгрузке. Локальный ключ source.key остаётся в закрытой папке. Псевдоним не подтверждает подлинность файла. Потеря ключа разрывает привязку. Сравнение выполняется только внутри одного профиля. Старые файлы без метки читаются отдельно. Повтор разрешён, замена другой версией без привязки отклоняется. Правила [сверки](../specification/11-data-integrity.md) исключают автоматическое удаление. Согласование действительных исправлений требует отдельного основания. Сравниваются проводки, а не изменения плавающей цены.

## Критерии завершения и проверки

- [x] Проверить переход от изменения к исполнению и сохранение прежних итогов при пропуске. Пройден node prototype/tests/history-changes-browser.cjs.
- [x] Набор Python из [TASK-182](TASK-182-history-local-store.md) с дополнениями, 67 тестов. Пройдены 110 тестов node --test prototype/tests/*.test.cjs и node prototype/scripts/build.cjs --check.
- [x] python experiments/python/tickmill_dashboard.py и --check, node prototype/tests/history-browser.cjs на локальной демоистории в Edge. Сверены все 326 дат и 1 296 страниц. Отдельно проверена сборка python experiments/python/history_lab.py --check.
- [x] python experiments/python/document_checks.py, git diff --check, контроль новых файлов, ID, ссылок и статусов.

## Передача

Изменены tickmill_capture.py, tickmill_store.py, tickmill_dashboard.py, test_tickmill_store.py, history.js, history.css, prototype/README.md и спецификация 14. Добавлен history-changes-browser.cjs. Обновлены также TASK, отчёт, mt5-guide, спецификация 20, статус и история изменений. Терминалы не запускались. Далее TASK-185, подключить сравнение издержек и проводок по символам, Magic и группам к истории v1.
