# TASK-144 — Вклад от торговли по позициям

## Результат

Done · локальная проверка MVP · [HISTORY-27](../research/history-contribution-results.md) · [FR-DASH](../specification/03-functional-requirements.md). За 2 января на учебном счёте +15 USD проводок и −7,50 USD изменения переоценки дали +7,50 USD вклада. Раскрываются шесть позиций, обе оценки и проводки внутри периода. При пропуске границы вклад недоступен.

## Границы

Для MET-DASH-004 и FR-DASH-003/005 проследить совокупный вклад от торговли от сводки до отдельных позиций. Проверить перенос без проводок, частичный выход, фильтры, границы и отдельный учёт внешних движений. Только синтетическая история v2. Без торговых вызовов, подключения к MT5, приватной выгрузки и изменений ADR.

## Критерии завершения

- [x] Подтверждена сумма шести позиций, отдельно проверены #103 и #302, перенос без проводок и нулевой вклад.
- [x] Отсутствие снимка оставляет проводки доступными. Дубли на одной границе и конфликт идентичности отклонены.
- [x] Проверены детализация, выбор по символу, разделение проводок и вклада по обоим языкам и ширина 360 пикселей.

## Проверки

| Команда | Условия и цель | Получено |
|---|---|---|
| [Python из TASK-142](TASK-142-history-episode.md) | Python 3.14 и .venv с NumPy | 233 + 10 прошли |
| `node --test prototype/tests/*.test.cjs` и `node prototype/scripts/build.cjs --check` | Из корня, Node.js 26 | 73 из 73, сборка совпала |
| `node prototype/tests/history-open-browser.cjs --preview` и десять сценариев [TASK-136](TASK-136-history-winners.md) без флага | Edge без сети, Playwright, 1360, 768 и 360 пикселей | 11 из 11 |
| `python experiments/python/document_checks.py` и `git diff --check` | Ссылки, ID, формат, новые файлы проверены отдельно | Пройдено |

## Передача

- В `prototype/` — `src/analytics/history-tools.js`, `tests/history-tools.test.cjs`, `src/pages/history.js`, `src/styles/history.css` и `tests/history-open-browser.cjs`.
- Задача и результаты, [метод](../analytics/financial-model.md), [прослеживаемость](../specification/20-traceability.md), [MT5 Guide](../research/mt5-guide.md), README [прототипа](../../prototype/README.md) и [опытов](../../experiments/README.md), [статус](../../PROJECT_STATUS.md), [история](../../CHANGELOG.md).

Далее TASK-145 / HISTORY-28. Сравнить проводки и вклад по Magic и группам на горизонтальной диаграмме, раскрывать состав с сохранением фильтров и исключать двойной учёт пересечений.
