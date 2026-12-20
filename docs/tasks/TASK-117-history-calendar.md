# TASK-117 — Календарь, имена и группы в истории Tickmill-Demo

## Результат

Done · локальная проверка MVP · 20.12.2026 · [HISTORY-02](../research/history-groups-results.md). Владелец выбирает отчётный период и сравнивает советников по собственным названиям и группам. Зависимости — [HISTORY-01](../research/tickmill-history-results.md), [FR-DASH-001 и FR-DASH-002](../specification/03-functional-requirements.md), [шкала времени](../specification/12-time-model.md).

## Границы

Автономная страница из сохранённой выгрузки, RU и EN. Данные и снимки экрана остаются в приватном каталоге. Без запуска терминала, изменений архитектуры, автоторговли, публикации или повторной выгрузки. Главные риски — сдвиг на выходных, потеря владельца на закрытии и двойной учёт.

## Критерии завершения

- [x] День, неделя, месяц, квартал, год, вся история и произвольный диапазон доступны. Прошлый период полный, текущий ограничен снимком.
- [x] Подтверждены суммы двух месяцев, полночь, переход года и високосный февраль.
- [x] Владелец задаётся при входе. Имя и две пересекающиеся группы сохраняются после перезагрузки. Общие операции и открытые позиции учтены однократно.
- [x] Обновлены требования и статус. Ограничения перечислены в HISTORY-02.

## Проверки

| Команда из корня | Условия | Ожидается | Получено |
|---|---|---|---|
| `node --test prototype/tests/*.test.cjs` | Синтетика | Проход | 43 из 43 |
| `python -m unittest discover -s experiments/python -p test_tickmill_dashboard.py` | Импорт | Проход | 5 из 5 |
| `python experiments/python/tickmill_dashboard.py` | Приватный JSON | Обновление HTML | Собран |
| `node prototype/tests/history-browser.cjs --preview` | Playwright, Edge без сети, отдельный профиль | Сверка итогов, фильтры, группы, RU/EN, экран 360–1440 | Пройдено |

## Передача

Изменены `experiments/python/tickmill_dashboard.py`, в `prototype/src/` — `analytics/history-tools.js`, `components/history-groups.js`, `pages/history.js`, `styles/history.css`. Проверки в `prototype/tests/history-tools.test.cjs` и `prototype/tests/history-browser.cjs`. Обновлены `prototype/README.md`, разделы спецификации 03, 12, 15, указатель MT5 Guide, история изменений и статус. Далее — сводка по месяцам с переходом к сделкам выбранного месяца.
