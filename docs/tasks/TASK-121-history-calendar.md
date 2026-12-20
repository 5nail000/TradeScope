# TASK-121 — Календарь результатов по дням

## Результат

Done · локальная проверка MVP · [HISTORY-06](../research/history-calendar-results.md) · [FR-DASH-001, FR-DASH-005](../specification/03-functional-requirements.md). Владелец открывает день в выбранном месяце, видит исполнения и может вернуться к тем же фильтрам.

## Границы

Автономная страница RU/EN для снимка [HISTORY-01](../research/tickmill-history-results.md). Даты по [правилам календаря](../specification/12-time-model.md). Риски — смешение отсутствия операций с нулём, расширение диапазона и повторный учёт при пересечении групп. Терминал не запускался. Новый импорт и публикация не выполнялись.

## Критерии завершения

- [x] Суммы дней совпадают с проводками и итогом каждого месяца.
- [x] Различаются ноль, дни без операций, непопадающие в выборку и отсутствующие в снимке даты.
- [x] Переход к сделкам и возврат сохраняют месяц, символ, пересекающиеся группы и фильтры. Доступны два языка и компактный список на телефоне.

## Проверки

| Команда из корня | Условия | Ожидается | Получено |
|---|---|---|---|
| `node --test prototype/tests/*.test.cjs` | Синтетика | Проход | 51 из 51 |
| `python -m unittest discover -s experiments/python -p test_tickmill_dashboard.py` | Импорт | Проход | 5 из 5 |
| `python experiments/python/tickmill_dashboard.py` | Приватный JSON | Обновление HTML | Собран |
| `node prototype/tests/history-browser.cjs --preview` | Playwright, Edge без сети, отдельный профиль | Сверка дней и месяцев, переходы, RU/EN, экран 360–1440 px | Пройдено |

## Передача

В `prototype/src/` изменены `analytics/history-tools.js`, `pages/history.js`, `styles/history.css`. Проверки в `prototype/tests/history-tools.test.cjs` и `prototype/tests/history-browser.cjs`. Обновлены `prototype/README.md`, спецификация времени, указатель MT5 Guide, статус и журнал изменений. Далее — локальная подготовка импорта временных меток ордеров для анализа исполнения.
