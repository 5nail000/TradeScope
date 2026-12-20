# TASK-056 · Контекст отбора, комиссии и интервалы исполнения

## Результат

Done · локальная доработка Dialog 025 перед независимой проверкой. [Контроль](../prototype/standalone-checks.md) по TEST-UI-001, TEST-LAT-002, FR-DASH-005 и FR-LAT-007.

## Границы

Автономные данные. На графике комиссий показана только явно проведённая составляющая издержек. Данные не позволяют установить стоимость всех задержек. Переключатель исхода на обзоре действует только на таблицу. Экспорт охватывает все страницы верхнего отбора. Полный аудит доступности не проводился.

## Критерии завершения

- [x] После просмотра группы восстановлены фокус, страница, отбор и сортировка.
- [x] Сумма подписанных комиссий сверена по проводкам без повторного вычитания.
- [x] Измеренные интервалы по диапазонам и пропуски дают 279 строк. Переключение языка сохраняет отбор.

## Проверки

`node --test prototype/tests/*.test.cjs` · 37/37. `node prototype/scripts/build.cjs --check` · сборка совпала. `node prototype/tests/browser.cjs` · Edge 159 без сети, клавиши Enter, Escape, End, 12 сочетаний ширины, языка и темы, открытие отчётов. Проверены 176 прибыльных выходов, полный отбор 279, 40 в диапазоне 500–999 мс и 2 без регистрации.

## Передача

В prototype изменены src/app.js, src/components/groups.js, src/charts/curve.js, src/analytics/execution.js, src/pages/overview.js, execution.js, cases.js и export.js, src/styles/base.css, tests/browser.cjs и README.md. Добавлен tests/intervals.test.cjs. Пересобран dist/TradeScope-Demo.html. Обновлены docs/prototype/standalone-checks.md, docs/specification/20-traceability.md, PROJECT_STATUS.md и CHANGELOG.md, добавлена эта задача. Далее Dialog 026.
