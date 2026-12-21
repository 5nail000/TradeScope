# TASK-181 · От истории Tickmill до исполнения за день

Done · Dialog 005 · [HISTORY-64](../research/history-imported-day-results.md) · [TEST-DASH-001](../specification/20-traceability.md#test-dash-001)

## Результат и границы

Владелец открывает [сохранённую историю](../specification/14-historical-import.md) с итогом последнего дня и находит конкретное исполнение. Возможная ошибка — смешать день снимка UTC, торговые проводки и текущую стоимость открытого остатка. Профили v1 и v2 раздельны. Проверка подключения B относится к POC-003 и не определяет возможность работы с выгрузкой.

## Критерии завершения

- [x] Сверить каждую дату, Balance, Equity и остатки. При отказе сохранить предыдущую страницу.
- [x] Показать результат выбора и счёта, отдельное движение средств, дату оценки и недоступность переоценки за период.
- [x] Открыть из списка конкретное исполнение. Проверить RU/EN, узкую ширину, ссылки и статусы.

## Проверки

| Проверка | Условия и результат |
|---|---|
| Из experiments/python, python -m unittest test_tickmill_dashboard test_order_timing test_statement_lab test_history_lab test_history_archive test_bench_profile test_tick_journal_report | 66 тестов, включая разный день при том же балансе, повторы и повторное закрытие имитатора окна |
| python experiments/python/tickmill_dashboard.py и node prototype/tests/history-browser.cjs | Edge офлайн, сохранённый v1. Все 32 исполнения последнего дня и сумма совпали. Открыта строка в позиции. Проверены месяц, группы и 360 px |
| node --test prototype/tests/*.test.cjs и node prototype/scripts/build.cjs --check | 110 тестов, сборка совпала |
| python experiments/python/history_lab.py --check и node prototype/tests/history-lab-browser.cjs | 7 учебных страниц, проверка пройдена отдельно от Tickmill |
| python experiments/python/document_checks.py, git diff --check, проверка новых файлов | См. статус проекта |
| run-tick-probe.ps1 -Trial Live | [Survey прерван без соединения](../research/dialog-005-gates.md). После правки закрытия повторный MT5 не запускался |

## Передача

Изменены tickmill_dashboard.py, test_tickmill_dashboard.py, history.js, history-browser.cjs, bench-profile.ps1, test_bench_profile.py, оба README экспериментов и прототипа, спецификации 14 и 20, история проверки, mt5-guide, dialog-005-gates, контекст, дорожная карта, статус и история изменений. Торговых действий не было. Следующий шаг — чтение сводки и исполнений из одного сохранённого среза с проверкой повторного импорта.
