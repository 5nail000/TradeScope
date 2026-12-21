# TASK-180 — Предупреждение о свопе в отчёте

## Результат

Done · [Приоритет рабочей версии](../../ROADMAP.md) · [HISTORY-63](../research/history-swap-warning-results.md) · [TEST-POS-001](../specification/20-traceability.md#test-pos-001). В описи и подробной выгрузке проверка свопа #302 отделена от сверки с тиком. Суммы сохранены. В обобщённой выгрузке предупреждений по позициям нет.

## Границы

Проверка на встроенной синтетической истории. Не подтверждает, что такое расхождение встречается у брокера. Только синтетика. Без MT5, VPS, приватных данных и изменения ADR.

## Критерии завершения

- [x] Проверены исходная и исправленная редакции, псевдоним позиции и отсутствие предупреждения в другой выборке.
- [x] Сохранённые HTML открыты без JavaScript. Проверена неизменность обобщённого результата.
- [x] Проверены RU/EN, ширина 360, 768 и 1360 пикселей, ссылки, статусы и идентификаторы.

## Проверки

| Команда | Условия и результат |
|---|---|
| Из `experiments/python` выполнить `python -m unittest test_history_archive test_history_lab test_history_open test_archive_lab test_overview_lab test_tickmill_dashboard test_history_projection test_statement_lab test_history_excursions test_history_money test_position_path test_historical_money` | Python 3.14, 127 из 127 |
| `node --test prototype/tests/*.test.cjs` и `node prototype/scripts/build.cjs --check` | Node.js 26, 110 из 110, сборка совпала |
| `python experiments/python/history_lab.py`, затем с `--check` | Семь файлов совпали побайтно |
| `node prototype/tests/history-lab-browser.cjs` и аналогично day, open, money, excursions, report, revision-reports | Edge офлайн, Playwright через NODE_PATH, семь сценариев прошли |
| `python experiments/python/document_checks.py`, `git diff --check` | Локальные ссылки и ID проверены. Новые файлы проверены отдельно |

## Передача

Код и тесты в этом шаге — `prototype/src/analytics/{history-tools,history-report}.js`, `prototype/src/pages/{history,history-excursions}.js`, `prototype/tests/history-report.test.cjs`, `prototype/tests/{history-lab,history-report,history-revision-reports}-browser.cjs`. Обновлены [метод](../analytics/position-lifecycle.md), [прослеживаемость](../specification/20-traceability.md), [MT5 Guide](../research/mt5-guide.md), README [опытов](../../experiments/README.md) и [прототипа](../../prototype/README.md), [статус](../../PROJECT_STATUS.md) и [история](../../CHANGELOG.md). Добавлены эта задача и результаты.

Далее TASK-181 / HISTORY-64. Приоритет рабочей версии — пройти от формата выгрузки MT5 через сверку дневного итога до исходных операций без учебных подстановок. Сначала установить конкретный пробел действующего импорта. Приватные данные и подключения не использовать. Новые учебные сценарии свопа отложены.
