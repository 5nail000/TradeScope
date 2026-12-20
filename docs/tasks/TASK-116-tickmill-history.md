# TASK-116 — Импорт истории Tickmill-Demo на дашборд

[Статус](../../PROJECT_STATUS.md) · [План](../../ROADMAP.md) · [Импорт](../specification/14-historical-import.md) · [Версии советников](../specification/15-expert-deployments.md)

## Результат

Done · 20.12.2026. По запросу владельца пройден путь от истории инвесторского демотерминала до локального дашборда с детализацией до позиции и исполнения. [HISTORY-01](../research/tickmill-history-results.md) · Dialog 007, 008 и 018 · FR-DASH-001–005 в части истории и проводок. Продуктовый сервер, живая доставка и утверждение ADR не входили в задачу.

## Границы

Только выделенный H, инвестор Tickmill-Demo с выключенной автоторговлей. Данные и итоговая страница исключены из Git. Риски включают смешение учебных и фактических данных, неверное отнесение выхода, двойной учёт балансовых операций и подмену полной истории частичной.

## Критерии завершения

- [x] Сверить две выборки, ордера, баланс, остатки позиций и Equity. Закрыть только собственный терминал H.
- [x] Проверить простой и частичный выход с изменившимся Magic, отсутствие лишних повторов и отклонение непригодных данных.
- [x] Показать выбор советников, ручных входов и всего счёта, детали сделки, открытые позиции и ограничения покрытия.
- [x] Испытать автономную страницу RU/EN в Edge без сети, проверить исключение локальных данных из Git.

## Проверки

| Команда | Условия | Итог |
|---|---|---|
| `python experiments/python/tickmill_dashboard.py` | Сохранённая приватная выгрузка H | Страница собрана, расхождения с Balance и Equity нулевые |
| `python -m unittest discover -s experiments/python -p NAME` | test_tickmill_dashboard.py, test_historical_money.py, test_statement_lab.py, test_overview_lab.py | 5 + 15 + 8 + 8 прошли |
| `node prototype/scripts/build.cjs --check` и `node --test prototype/tests/*.test.cjs` | Отдельная учебная сборка | Сборка актуальна, 40 тестов прошли |
| `node prototype/tests/history-browser.cjs --preview` | Playwright, Edge без сети, ширина 1440, 390 и 360 | Графики, оба языка и темы, фильтры, таблицы и детализация работают |

## Передача

Добавлены tickmill_capture.py, tickmill_dashboard.py, test_tickmill_dashboard.py в experiments/python, pages/history.js и styles/history.css в prototype/src, prototype/tests/history-browser.cjs, отчёт HISTORY-01 и эта задача. Обновлены общий график curve.js, инструкции экспериментов и прототипа, спецификация импорта, индекс MT5 Guide, статус и история. Далее связать Magic и символ с пользовательскими именами и пересекающимися группами в приватной версии.
