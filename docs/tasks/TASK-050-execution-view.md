# TASK-050 · Окна исполнения и опорная котировка

## Результат

Done · локальная проверка [Dialog 020](../../prototype/README.md) по TEST-LAT-002, FR-LAT-007 и FR-EXEC-001. Внутри однородной серии доступен переход к каждому окну.

## Границы

Автономные данные. Одна закрывающая сделка на ордер в основной серии. Интервал регистрации не измеряет время до ответа. Цена выражена учебным индексом, опора синтетическая. Поведение реального брокера не исследовалось.

## Критерии завершения

- [x] Сверены три окна, единичный выброс, доли и потеря метки.
- [x] Проверена сторона закрытия, знак отклонения, пропуск, устаревание и будущая котировка.
- [x] В браузере проверены 60 ордеров, отбор 20, переход к исполнению и просмотр опоры.

## Проверки

`node --test prototype/tests/*.test.cjs` · 17/17. `node prototype/tests/browser.cjs` · Edge 159 без сети, включая переход по третьему окну. `node prototype/scripts/build.cjs --check` · воспроизводимая сборка.

## Передача

Добавлены prototype/src/analytics/execution.js, src/pages/execution.js, tests/execution.test.cjs и эта задача. Обновлены prototype/scripts/build.cjs, src/app.js, src/styles/base.css, tests/browser.cjs, prototype/README.md, PROJECT_STATUS.md и CHANGELOG.md. Далее Dialog 021.
