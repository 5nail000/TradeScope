# TASK-179 — Два переноса и частичная проводка свопа

## Результат

Done · [Приоритет рабочей версии](../../ROADMAP.md) · [HISTORY-62](../research/history-daily-swaps-results.md) · [TEST-POS-001](../specification/20-traceability.md#test-pos-001). На странице риска добавлен отдельный пример BUY #401. Два начисления −0,50 и −0,90 USD переходят в проводки частями. После закрытия итог +14,60 USD. Пример исключён из рейтинга и сводки.

## Границы

Подписанные суммы в целых центах USD для каждого дня LAB-UTC. Режим отдельного денежного начисления. Для реального сервера остаётся POC-010. Только синтетика. Без MT5, VPS, приватных данных и изменения ADR.

## Критерии завершения

- [x] Сверены две границы, частичное проведение −0,20 USD, начисленный остаток −1,20 USD и его погашение. Срез до закрытия совпал с пройденной частью полного пути.
- [x] Нет разбивки, пропуск даты, неверная дата или сумма, нецелые центы и преждевременное списание блокируют зависимые показатели. Проводки и ценовой путь сохраняются.
- [x] Проверены RU/EN, ширина 360, 768 и 1360 пикселей, ссылки, статусы и идентификаторы.

## Проверки

| Команда | Условия и результат |
|---|---|
| Из `experiments/python` выполнить `python -m unittest test_history_archive test_history_lab test_history_open test_archive_lab test_overview_lab test_tickmill_dashboard test_history_projection test_statement_lab test_history_excursions test_history_money test_position_path test_historical_money` | Python 3.14, 127 из 127 |
| `node --test prototype/tests/*.test.cjs` и `node prototype/scripts/build.cjs --check` | Node.js 26, 109 из 109, сборка совпала |
| `python experiments/python/history_lab.py`, затем с `--check` | Семь файлов совпали побайтно |
| `node prototype/tests/history-lab-browser.cjs` и аналогично day, open, money, excursions, report, revision-reports | Edge офлайн, Playwright через NODE_PATH, семь сценариев прошли |
| `python experiments/python/document_checks.py`, `git diff --check` | Локальные ссылки и ID проверены. Новые файлы проверены отдельно |

## Передача

Код и тесты в этом шаге — `experiments/python/{history_money,history_open,history_lab,test_history_money}.py`, `prototype/src/pages/{history,history-money}.js`, `prototype/tests/history-lab-browser.cjs`. Обновлены [метод](../analytics/position-lifecycle.md), [прослеживаемость](../specification/20-traceability.md), [MT5 Guide](../research/mt5-guide.md), README [опытов](../../experiments/README.md) и [прототипа](../../prototype/README.md), [статус](../../PROJECT_STATUS.md) и [история](../../CHANGELOG.md). Добавлены эта задача и результаты.

Далее TASK-180 / HISTORY-63. Показать конфликт свопа #302 отдельно от сверки котировки в описи и подробном отчёте. Проверить фильтры и обобщённую выгрузку. Только синтетика.
