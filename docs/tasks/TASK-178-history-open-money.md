# TASK-178 — Денежный путь открытой позиции и перенос свопа

## Результат

Done · [Приоритет рабочей версии](../../ROADMAP.md) · [HISTORY-61](../research/history-open-money-results.md) · [TEST-POS-001](../specification/20-traceability.md#test-pos-001). У SELL #301 минимум −50 USD по Ask, на срезе −30 USD. Для #302 найден своп без смены суток. Денежный минимум недоступен, исходные суммы сохранены. В отдельном варианте #103 проверено начисление при переносе и однократный учёт при закрытии.

## Границы

Проверен отдельный денежный своп через одну полночь LAB-UTC. Для нескольких дней нужны суммы каждого переноса. Условия реального сервера не проверялись. Только синтетика. Без MT5, VPS, приватных данных и изменения ADR.

## Критерии завершения

- [x] Для SELL проверены оба тика на срезе и минимум внутри одной миллисекунды. При пропуске есть причина, без размера пункта доступен денежный путь.
- [x] Проверены положительное и отрицательное начисления, отсутствие перехода суток, неопределённый порядок, сохранение проводок и расчёт до и после закрытия.
- [x] Проверены RU/EN, ширина 360, 768 и 1360 пикселей, ссылки, статусы и идентификаторы.

## Проверки

| Команда | Условия и результат |
|---|---|
| Из `experiments/python` выполнить `python -m unittest test_history_archive test_history_lab test_history_open test_archive_lab test_overview_lab test_tickmill_dashboard test_history_projection test_statement_lab test_history_excursions test_history_money test_position_path test_historical_money` | Python 3.14, 125 из 125 |
| `node --test prototype/tests/*.test.cjs` и `node prototype/scripts/build.cjs --check` | Node.js 26, 109 из 109, сборка совпала |
| `python experiments/python/history_lab.py`, затем с `--check` | Семь файлов совпали побайтно |
| `node prototype/tests/history-lab-browser.cjs` и аналогично day, open, money, excursions, report, revision-reports | Edge офлайн, Playwright через NODE_PATH, семь сценариев прошли |
| `python experiments/python/document_checks.py`, `git diff --check` | Локальные ссылки и ID проверены. Новые файлы проверены отдельно |

## Передача

Код и тесты в этом шаге — `experiments/python/{history_money,history_archive,history_open,test_history_open,test_history_money}.py`, `prototype/src/pages/{history,history-money}.js`, `prototype/tests/{history-lab,history-open,history-money,order-timing}-browser.cjs`. Уточнены [денежная модель](../analytics/financial-model.md), [модель времени](../specification/12-time-model.md), [источники](../research/references.md) и [POC-010](../research/technical-experiments.md#poc-010). Обновлены [метод](../analytics/position-lifecycle.md), [прослеживаемость](../specification/20-traceability.md), [MT5 Guide](../research/mt5-guide.md), README [опытов](../../experiments/README.md) и [прототипа](../../prototype/README.md), [статус](../../PROJECT_STATUS.md) и [история](../../CHANGELOG.md). Добавлены эта задача и результаты.

Далее TASK-179 / HISTORY-62. Проверить несколько переносов по известным дневным суммам и частичную проводку. Без разбивки не распределять общий своп. Только синтетика.
