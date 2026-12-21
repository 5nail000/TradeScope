# TASK-169 — Ручное уточнение версий и SET

## Результат

Done · локальная проверка MVP · [HISTORY-52](../research/history-assignments-results.md) · [FR-VER-001/002](../specification/03-functional-requirements.md). Для учебной установки Orion можно изменить границы V1 / SET A и V2 / SET B и восстановить разметку любой редакции. Отбор по входу, выходу, всей жизни и смене периода меняет только перечень назначений и сумму его проводок. Закрытие в период версии не доказывает инициатора выхода.

## Границы

Только синтетическая история v2, [периоды версий](../specification/15-expert-deployments.md). Без внешних подключений, доступа к приватным снимкам и изменения ADR. Только одна явно назначенная учебная установка, V1 / SET A и V2 / SET B. Файлы SET не требуются. Время LAB-UTC.

## Критерии завершения

- [x] Граница 10:00 и исправление на 11:00 проверены. Изменение границы у #103 не поменяло три исполнения. Конфликт и пробел блокируют полную атрибуцию.
- [x] Проверены конфликт, разрыв, неизвестная версия, старые редакции, неизменность исполнений и отказ хранилища.
- [x] Проверены RU/EN, узкий экран, локальные ссылки и уникальность ID.

## Проверки

| Команда | Условия | Получено |
|---|---|---|
| В `experiments/python` выполнить `python -m unittest test_history_lab test_history_open test_deployment_lab test_role_lab test_tickmill_dashboard` | Python 3.14 | 41 из 41 |
| `node --test prototype/tests/*.test.cjs`, `node prototype/scripts/build.cjs --check` | Node.js 26 | 104 из 104, сборка совпала |
| `python experiments/python/history_lab.py` и повторно с `--check` | Автономная сборка | 6 файлов совпали |
| `node prototype/tests/history-assignments-browser.cjs` и аналогично day, lab, report | Edge, RU/EN, без сети | 4 из 4 |
| `python experiments/python/document_checks.py`, `git diff --check` | Новые файлы проверены отдельно | Пройдено |

## Передача

- Изменены `prototype/src/analytics/history-assignments.js`, `prototype/src/pages/history-assignments.js`, `prototype/src/pages/history.js`, `prototype/src/styles/history.css`, `experiments/python/history_open.py`, `experiments/python/tickmill_dashboard.py`, `prototype/tests/history-assignments.test.cjs`, `prototype/tests/history-assignments-browser.cjs`.
- Задача и результаты, [метод](../specification/15-expert-deployments.md), [прослеживаемость](../specification/20-traceability.md), [MT5 Guide](../research/mt5-guide.md), README [прототипа](../../prototype/README.md) и [опытов](../../experiments/README.md), [статус](../../PROJECT_STATUS.md), [история](../../CHANGELOG.md).

Далее TASK-170 / HISTORY-53. Соединить проверяемый архив сделок, эталон дневного расчёта и автономную сборку. Проверить повтор импорта, исправление, недоступность подтверждённого результата без покрытия и воспроизводимость старого среза. Только синтетика.
