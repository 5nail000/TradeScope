# TASK-176 — Денежный путь на историческом срезе

## Результат

Done · [Приоритет рабочей версии](../../ROADMAP.md) · [HISTORY-59](../research/history-period-money-results.md) · [TEST-POS-001](../specification/20-traceability.md#test-pos-001). На конец 1 января у BUY #103 минимум −25 USD, время в убытке 2 899 мс. Проведено +4 USD, остаток 0,6 лота оценён в +6 USD. Итог +10 USD, разница со снимком 0,00 USD.

## Границы

Один вход, начальная оценка до расходов равна нулю, нет непроведённого свопа. Сверка суммы не подтверждает цену снимка. Только синтетика. Без MT5, VPS, приватных данных и изменения ADR.

## Критерии завершения

- [x] В обеих редакциях сверены пять событий до полуночи. Финальный результат и удержание прибыли до закрытия недоступны.
- [x] Проверены расхождение +3 USD, неизвестный контракт, неполная группа, равные метки, неверные объёмы при верном остатке и переход к полной истории.
- [x] Проверены RU/EN, ширина 360, 768 и 1360 пикселей, ссылки, статусы и идентификаторы.

## Проверки

| Команда | Условия и результат |
|---|---|
| Из `experiments/python` выполнить `python -m unittest test_history_archive test_history_lab test_history_open test_archive_lab test_overview_lab test_tickmill_dashboard test_history_projection test_statement_lab test_history_excursions test_history_money test_position_path test_historical_money` | Python 3.14, 118 из 118 |
| `node --test prototype/tests/*.test.cjs` и `node prototype/scripts/build.cjs --check` | Node.js 26, 107 из 107, сборка совпала |
| `python experiments/python/history_lab.py`, затем с `--check` | Семь файлов совпали побайтно |
| `node prototype/tests/history-lab-browser.cjs` и аналогично day, open, money, excursions, report, revision-reports | Edge офлайн, Playwright через NODE_PATH, семь сценариев прошли |
| `python experiments/python/document_checks.py`, `git diff --check` | Локальные ссылки и ID проверены. Новые файлы проверены отдельно |

## Передача

Код и тесты в этом шаге — `experiments/python/{history_money,history_archive,test_history_archive}.py`, `prototype/src/pages/{history,history-money}.js`, `prototype/src/analytics/history-report.js`, `prototype/tests/history-lab-browser.cjs`. Обновлены [метод](../analytics/position-lifecycle.md), [прослеживаемость](../specification/20-traceability.md), [MT5 Guide](../research/mt5-guide.md), README [опытов](../../experiments/README.md) и [прототипа](../../prototype/README.md), [статус](../../PROJECT_STATUS.md) и [история](../../CHANGELOG.md). Добавлены эта задача и результаты.

Далее TASK-177 / HISTORY-60. Вывести в исторической описи минимум и статус сверки суммы с переходом к событию. Сохранить отдельную сверку цены текущего снимка. Только синтетика.
