# TASK-177 — Риск в исторической описи

## Результат

Done · [Приоритет рабочей версии](../../ROADMAP.md) · [HISTORY-60](../research/history-inventory-risk-results.md) · [TEST-POS-001](../specification/20-traceability.md#test-pos-001). В сводке за 1 января рядом с плавающим итогом #103 видны минимум −25 USD и сверка суммы +6 USD. Строка открывает тик минимума в 23:59:55.100.

## Границы

Историческая опись содержит сумму без независимой цены. Текущая опись сверяет также цену. Минимумы позиций не суммируются. Только синтетика. Без MT5, VPS, приватных данных и изменения ADR.

## Критерии завершения

- [x] Проверены прямой переход к минимуму и сохранение среза в обеих редакциях, смена символа и пустая выборка.
- [x] Проверены различия суммы, цены, недоступной оценки и отсутствующего источника. В экспорт проходят только разрешённые статусы.
- [x] Проверены RU/EN, ширина 360, 768 и 1360 пикселей, ссылки, статусы и идентификаторы.

## Проверки

| Команда | Условия и результат |
|---|---|
| Из `experiments/python` выполнить `python -m unittest test_history_archive test_history_lab test_history_open test_archive_lab test_overview_lab test_tickmill_dashboard test_history_projection test_statement_lab test_history_excursions test_history_money test_position_path test_historical_money` | Python 3.14, 118 из 118 |
| `node --test prototype/tests/*.test.cjs` и `node prototype/scripts/build.cjs --check` | Node.js 26, 109 из 109, сборка совпала |
| `python experiments/python/history_lab.py`, затем с `--check` | Семь файлов совпали побайтно |
| `node prototype/tests/history-lab-browser.cjs` и аналогично day, open, money, excursions, report, revision-reports | Edge офлайн, Playwright через NODE_PATH, семь сценариев прошли |
| `python experiments/python/document_checks.py`, `git diff --check` | Локальные ссылки и ID проверены. Новые файлы проверены отдельно |

## Передача

Код и тесты в этом шаге — `prototype/src/analytics/history-tools.js`, `prototype/src/pages/{history,history-excursions}.js`, `prototype/tests/{history-tools.test,history-report.test,history-lab-browser}.cjs`. Обновлены [метод](../analytics/position-lifecycle.md), [прослеживаемость](../specification/20-traceability.md), [MT5 Guide](../research/mt5-guide.md), README [опытов](../../experiments/README.md) и [прототипа](../../prototype/README.md), [статус](../../PROJECT_STATUS.md) и [история](../../CHANGELOG.md). Добавлены эта задача и результаты.

Далее TASK-178 / HISTORY-61. Рассчитать предварительные денежные пути текущих открытых позиций. Проверить SELL #301 по Ask, пропуски, расхождение и неизвестное время свопа #302. Только синтетика.
