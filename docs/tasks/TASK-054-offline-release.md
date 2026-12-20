# TASK-054 · Автономная сборка и отчёты

## Результат

Done · локальная проверка [Dialog 025](../prototype/standalone-checks.md) по TEST-DEMO-001, TEST-UI-001 и TEST-OUT-001. [Как открыть](../../prototype/README.md).

## Границы

Автономный HTML и искусственные данные. Учебные случаи вне основной истории помечены. Синтетические суммы и метки не относятся к владельцу. Нет обещания анонимности. Проект не подключает терминал или брокера.

## Критерии завершения

- [x] Повторная сборка совпала. Доступны 17 исходных и 5 дополнительных сценариев.
- [x] Проверены навигация, выборка, расчёты и состояния экрана в Edge без сети.
- [x] Две выгрузки открыты отдельными страницами. Контрольные строки и недопустимые поля отсутствуют.
- [x] Описаны ограничения и материалы для независимой проверки.

## Проверки

`node --test prototype/tests/*.test.cjs` · 34/34. `node prototype/tests/browser.cjs` · автономный Edge 159.0.4402.72. Контроль сборки и проверка фикстур перечислены в [протоколе](../prototype/standalone-checks.md).

## Передача

В prototype добавлены src/analytics/cases.js, report.js, snapshot.js, src/pages/balance.js, cases.js, export.js, tests/cases.test.cjs и report.test.cjs. Изменены src/app.js, src/components/icons.js, src/styles/base.css, scripts/build.cjs, tests/browser.cjs и README.md. Добавлены эта задача и протокол. Обновлены README.md проекта, docs/specification/20-traceability.md, PROJECT_STATUS.md и CHANGELOG.md. Далее независимый Dialog 026.
