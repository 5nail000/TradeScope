# TASK-204 · Два снимка Tickmill и ордера без исполнений

Done · Dialog 005 · HISTORY-85 · [Статус](../../PROJECT_STATUS.md) · [Протокол проверки](../research/history-pair-results.md)

## Результат и границы

Владелец может [собрать пару](../../experiments/README.md#history-85) с одним входом, проверить источник, состав ордеров и сравнить Equity. Цель приёмки — проверить на данных брокера путь от MT5 до карточки позиции. Доступ разрешён на инвесторской демо-копии H. После запуска владельцем обе версии проверены на данных демосчёта. Профиль Hedging USD обязателен. Производственный сервер, VPS и торговые вызовы за рамками проверки. [ADR-004](../architecture/adr/ADR-004-storage.md) остаётся предложением.

## Критерии завершения

- [x] Две версии одного источника проверяются даже при неизменной Equity. Смена прав, потеря связи, исправление и остановка не дают ложного успешного результата.
- [x] Статусы ордеров без исполнений показаны для v2. Для v1 видна только разница. Тест отдельно пересчитывает интервалы по исходным строкам.
- [x] На фактическом v2 пройти --orders --coverage, сборку и --orders --check, подтвердить связь ордера с исполнениями в Edge.
- [x] На двух фактических версиях одного источника сверить остаток, вклад позиций, изменение Equity и внешнее движение средств.

## Проверки

| Команда | Вход и результат |
|---|---|
| Из experiments/python выполнить python -m unittest test_tickmill_dashboard test_order_timing test_statement_lab test_history_lab test_history_archive test_tickmill_store test_history_projection test_revision_store test_tickmill_observer test_protocol_lab test_publication_lab test_delivery test_continuity_lab test_flow_lab test_overview_lab | 137 тестов пройдены, в том числе полный CLI с имитацией API |
| node --test prototype/tests/*.test.cjs | 116 пройдены |
| node prototype/scripts/build.cjs --check и python experiments/python/history_lab.py, затем --check | Автономные сборки проверены |
| python experiments/python/tickmill_dashboard.py с --coverage, без параметров и с --check | Сохранённый v1 совпал с SQLite и страницей |
| node prototype/tests/history-v2-browser.cjs --fixture | Синтетическая пара проверена в Edge |
| Из prototype/tests выполнить node для history-browser.cjs, history-orders-browser.cjs, history-observer-browser.cjs, history-changes-browser.cjs и history-session-browser.cjs | Пройдены сохранённый v1 и имитации v2, наблюдатель, версия с исправлением и просмотр |
| python experiments/python/tickmill_dashboard.py --orders --coverage | После запуска владельцем проверены 33 275 ордеров, 28 331 исполнение. Повторная сборка --orders и --orders --check прошли по 327 датам, 1 297 страницам |
| python experiments/python/document_checks.py, git status --short --branch, git diff --check | 465 документов, 5 885 ссылок и 204 записи MT5 Guide без ошибок. Новые файлы отдельно проверены на пробелы и признаки секретов. В Git нет содержимого private |

Дополнительно выполнен node prototype/tests/history-v2-browser.cjs без --fixture. Сверены реальные остатки, все 38 изменившихся вкладов, интервалы, статусы и переход к исполнению. Результат и ограничения приведены в [протоколе](../research/history-pair-results.md#acceptance).

## Передача

Добавлены capture-tickmill.cmd, history-v2-browser.cjs, задача и отчёт. Изменены tickmill_capture.py, test_tickmill_observer.py, order_timing.py, test_order_timing.py, prototype/src/pages/history.js, experiments/README.md, MT5 Guide, контекст, дорожная карта, статус и история изменений. Продолжение — [TASK-205](TASK-205-history-order-details.md). Привязку v1 к v2 не выполняли.
