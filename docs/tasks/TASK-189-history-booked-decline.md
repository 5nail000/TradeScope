# TASK-189 · Просадка по проводкам одной миллисекунды

Done · Dialog 005 · [HISTORY-72](../research/history-booked-decline-results.md) · [TEST-DASH-001](../specification/20-traceability.md#test-dash-001)

## Результат и границы

В истории Tickmill график и рейтинг теперь объединяют проводки с одинаковым временем MT5. Вклад каждого Magic в снижение ведёт к исходным исполнениям. Дневная просадка изменилась на 14 из 325 торговых дней, суммы проводок сохранились.

[booked-decline-v1](../analytics/financial-model.md#booked-decline) измеряет наблюдаемое снижение проведённого результата выборки со знаком минус. Плавающая оценка и внешние движения исключены. Порядок внутри миллисекунды не установлен. Это отдельная метрика от просадки Balance и Equity.

## Критерии завершения и проверки

- [x] Сверить все торговые дни, сумму вкладов и возврат. Пройдены prototype/tests/history-booking-path.test.cjs и node prototype/tests/history-session-browser.cjs. Для MET-DASH-006 зафиксирован booked-decline-v1.
- [x] Набор Python из [TASK-182](TASK-182-history-local-store.md) с дополнениями, 68 тестов. Пройдены 113 тестов node --test prototype/tests/*.test.cjs и node prototype/scripts/build.cjs --check.
- [x] python experiments/python/tickmill_dashboard.py и --check, node prototype/tests/history-browser.cjs на локальной демоистории в Edge. Сверены все 326 дат и 1 296 страниц. Отдельно проверена сборка python experiments/python/history_lab.py --check.
- [x] python experiments/python/document_checks.py, git diff --check, контроль новых файлов, ID, ссылок и статусов.

## Передача

Изменены history-tools.js, history.js, history.css, history-browser.cjs, prototype/README.md, финансовая модель и каталог метрик. Добавлен history-booking-path.test.cjs. Обновлены также TASK, отчёт, mt5-guide, спецификация 20, статус и история изменений. Терминалы не запускались. Далее TASK-190, измерить и при необходимости ускорить переключение аналитики на полной истории.
