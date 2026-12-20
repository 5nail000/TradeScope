# TASK-120 — Закрытые позиции в истории Tickmill

## Результат

Done · локальная проверка MVP · [HISTORY-05](../research/history-closed-results.md) · [FR-POS-001, FR-POS-002, FR-DASH-005](../specification/03-functional-requirements.md). Владелец может сравнить чистый итог закрытых позиций с проводками выбранного периода и открыть позицию, повлиявшую на расхождение.

## Границы

Автономная страница RU/EN для снимка [HISTORY-01](../research/tickmill-history-results.md), переход в [карточку позиции](../research/history-position-results.md). Риски — потеря входных комиссий, включение неполных закрытий, повтор операций пересекающихся групп. Без запуска терминала и новых данных.

## Критерии завершения

- [x] Закрытия отобраны по последнему выходу с учётом всех проведённых сумм позиции.
- [x] Поправки со знаком объясняют расхождение за оба проверенных месяца. Обе группы доступны до отдельной позиции.
- [x] Нулевой итог отличим от отсутствия закрытий. Фильтр отдельных исполнений не исключает расходы позиции.
- [x] Проверены сортировка, страницы, возврат, период, символ и пересекающиеся группы.

## Проверки

| Команда из корня | Условия | Ожидается | Получено |
|---|---|---|---|
| `node --test prototype/tests/*.test.cjs` | Синтетика | Проход | 49 из 49 |
| `python -m unittest discover -s experiments/python -p test_tickmill_dashboard.py` | Импорт | Проход | 5 из 5 |
| `python experiments/python/tickmill_dashboard.py` | Приватный JSON | Обновление HTML | Собран |
| `node prototype/tests/history-browser.cjs --preview` | Playwright, Edge без сети, отдельный профиль | Независимая сверка сумм, карточка, выборка и переходы | Пройдено |

## Передача

В `prototype/src/` изменены `analytics/history-tools.js`, `pages/history.js`, `styles/history.css`. Проверки в `prototype/tests/history-tools.test.cjs` и `prototype/tests/history-browser.cjs`. Обновлены `prototype/README.md`, модель позиции, указатель MT5 Guide, статус и журнал изменений. Далее — дневные результаты в календаре месяца и переход к операциям дня.
