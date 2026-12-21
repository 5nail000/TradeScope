# TASK-172 — Отчёты по двум редакциям сводки

## Результат

Done · [приоритет рабочей версии](../../ROADMAP.md) · [HISTORY-55](../research/history-revision-reports-results.md) · [TEST-OUT-001](../specification/20-traceability.md#test-out-001). Владелец может проверить состав выгрузок после изменения комиссии. Учитывались FR-REPORT-001, NFR-SEC-004/005 и NFR-OUT-001.

## Границы

Две страницы [HISTORY-54](../research/history-correction-results.md) с синтетическими операциями. Для проверки существующего формата достаточно сравнить сохранённые файлы и проверить запрет повторной обобщённой выдачи. Реальные данные, профили владельца, MT5 и внешняя передача исключены. ADR-017/018 без изменений.

## Критерии завершения

- [x] Сверены суммы и обе проводки OPEN-BUY у получателя. Первая копия сохранилась после подготовки второй.
- [x] Обобщённые отчёты двух редакций совпали побайтно по каждому языку. Контрольные идентификаторы в отчётах отсутствуют.
- [x] Проверены устаревший предпросмотр, одна общая позиция, открытие без сети и JavaScript, ширина 360 px.
- [x] Сверены документация, локальные ссылки, статусы и новые файлы.

## Проверки

| Команда | Условия и результат |
|---|---|
| `python experiments/python/history_lab.py --check` | Python 3.14, семь файлов совпали |
| `node --test prototype/tests/history-report.test.cjs` | Node.js 26, 6 из 6 |
| `node --check prototype/tests/history-revision-reports-browser.cjs` и запуск через `node prototype/tests/history-revision-reports-browser.cjs` | Локальный Playwright через NODE_PATH, Edge, 8 из 8 HTML, обе локали |
| `python experiments/python/document_checks.py` и `git diff --check` | Пройдены, новые файлы проверены отдельно |

## Передача

Добавлены [сценарий](../../prototype/tests/history-revision-reports-browser.cjs), эта задача и [результаты](../research/history-revision-reports-results.md). Обновлены [эксперименты](../../experiments/README.md), [MT5 Guide](../research/mt5-guide.md), [безопасность](../specification/16-security.md), [прослеживаемость](../specification/20-traceability.md), [статус](../../PROJECT_STATUS.md) и [история](../../CHANGELOG.md). Код формирования отчётов оставлен прежним.

Далее TASK-173 / HISTORY-56. Расширить сверку учебного архива на предыдущий день и период из двух дней. Отделить пополнение 100 USD от торгового итога, сохранить N/A при отсутствии начального снимка. Только синтетика.
