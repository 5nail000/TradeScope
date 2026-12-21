# TASK-183 · Давность и состав выгрузки

Done · Dialog 005 · [HISTORY-66](../research/history-export-status-results.md) · [Наблюдаемость](../specification/17-observability.md) · TEST-DASH-001

## Результат и границы

Владелец видит возраст локальной истории, последнюю сделку и ограничения расчётов. Исходная зависимость — [сохранённый срез](TASK-182-history-local-store.md). Время UTC не сравнивается с часами сделки MT5. Доступность сервера и терминала по файлу не определяется.

## Критерии завершения и проверки

- [x] Восстановить HTML командой python experiments/python/tickmill_dashboard.py --restore, затем сверить с --check. Проверены все 326 дат.
- [x] node prototype/tests/history-browser.cjs · Edge без сети, обе локали, 360 px, контролируемые часы, сохранение двух групп. После обнаруженной коллизии исправлена выдача ID, проверка повторена.
- [x] В отдельной странице Edge через setContent проверен учебный v2 из test_order_timing.sample и render(imported_snapshot(..., orders=True)). В обеих локалях совпадает число доступных интервалов. Реального v2 нет.
- [x] 64 теста Python по [набору TASK-182](TASK-182-history-local-store.md), 110 тестов node --test prototype/tests/*.test.cjs, node prototype/scripts/build.cjs --check, python experiments/python/history_lab.py --check и node prototype/tests/history-lab-browser.cjs. Проверены документация, git diff --check и отдельные новые файлы.

## Передача

Изменены history.js, history.css, history-groups.js, history-browser.cjs, prototype/README.md, спецификации 17 и 20, mt5-guide, отчёт HISTORY-66, статус и история. MT5 на этом шаге не запускался. Далее нужен контроль изменений между выгрузками для обновления данных наблюдателем. Рабочий сервер зависит от Dialog 005 и ADR.
