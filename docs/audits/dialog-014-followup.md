# Проверка исправлений по Dialog 014

20.12.2026 · [Исходный аудит](dialog-014.md) · [Условия допуска](../specification/19-acceptance-criteria.md) · [TASK-046](../tasks/TASK-046-audit-coverage.md)

По всем 23 замечаниям есть локальный пример или измерение с воспроизводимой проверкой. Это самопроверка автора. Ни одной строке не присвоен статус производственной приёмки. Ссылка на тест ведёт к набору, в котором проверяется соответствующий класс ошибок. Фактические прогоны MT5 отделены от синтетики в отчётах задач.

## Три критических ограничения

- AUD-001. До проверенной описи, подтверждения возможности возврата и отдельного решения владельца не переносить A на рабочую площадку.
- AUD-007. Локальная имитация потери очереди не доказывает сохранность подтверждения при физическом отказе узла.
- AUD-008. Отзыв и повторное назначение требуют проверки реальным клиентом. Успешный опыт на синтетических сессиях недостаточен.

## Связи с проверками

| Замечание | Задача | Материалы | Что установлено | Что осталось проверить или согласовать |
|---|---|---|---|---|
| AUD-001 | [45](../tasks/TASK-045-profile-gate.md) | [Результат](../research/profile-gate-results.md) · [Тест](../../experiments/python/test_profile_gate.py) | Лишний EA или остаток A блокирует проверку | Исходный и восстановленный состав реального демохостинга |
| AUD-002 | [37](../tasks/TASK-037-event-lag.md) | [Результат](../research/event-lag-results.md) · [Тест](../../experiments/python/test_event_lag.py) | Измерено ожидание до обработки пользовательских событий | Настоящий торговый поток с независимым знаменателем |
| AUD-003 | [38](../tasks/TASK-038-fence-warm.md) | [Результат](../research/fence-warm-results.md) · [Тест](../../experiments/python/test_fence_report.py) | Четыре опоздавших результата в двух опытах отклонены | Перенос проверки отказа диспетчера в MT5 и бессрочная блокировка |
| AUD-004 | [35](../tasks/TASK-035-archive.md) | [Результат](../research/archive-results.md) · [Тест](../../experiments/python/test_archive_lab.py) | Разрыв между сеансами отражён отдельно по символу | Непрерывность при независимых часах двух терминалов |
| AUD-005 | [35](../tasks/TASK-035-archive.md) | [Результат](../research/archive-results.md) · [Тест](../../experiments/python/test_archive_lab.py) | Потеря +10 и −10 обнаружена даже при нулевом расхождении | Контроль источника, независимый от архива |
| AUD-006 | [33](../tasks/TASK-033-continuity.md) | [Результат](../research/continuity-results.md) · [Тест](../../experiments/python/test_continuity_lab.py) | Одна проводка при разных источниках и сеансах | Единая транзакция рабочего хранилища |
| AUD-007 | [33](../tasks/TASK-033-continuity.md) | [Результат](../research/continuity-results.md) · [Тест](../../experiments/python/test_continuity_lab.py) | Восстановление из отдельного журнала при утрате очереди | Действительно независимые узлы и физический отказ |
| AUD-008 | [33](../tasks/TASK-033-continuity.md) | [Результат](../research/continuity-results.md) · [Тест](../../experiments/python/test_continuity_lab.py) | Старое назначение отвергнуто после отзыва | Смена ключей и повтор на клиенте MT5 |
| AUD-009 | [36](../tasks/TASK-036-ping.md) | [Результат](../research/ping-results.md) · [Тест](../../experiments/python/test_ping_lab.py) | Скрытая секунда не выводится из истории | Границы запроса закрытого EA и источник задержки |
| AUD-010 | [35](../tasks/TASK-035-archive.md) | [Результат](../research/archive-results.md) · [Тест](../../experiments/python/test_statement_lab.py) | Пересмотр +19 и возврат расхода разведены по дням | Реальная цепочка отмены и её подтверждение брокером |
| AUD-011 | [34](../tasks/TASK-034-audit-math.md) | [Результат](../research/audit-math-results.md) · [Тест](../../experiments/python/test_audit_math.py) | Вывод 400 отделён от скорректированной просадки 30 | Доказательство покрытия снимков счёта |
| AUD-012 | [34](../tasks/TASK-034-audit-math.md) | [Результат](../research/audit-math-results.md) · [Тест](../../experiments/python/test_audit_math.py) | Смена размера пункта меняет экстремум в пунктах | Исторические параметры символов |
| AUD-013 | [39](../tasks/TASK-039-close-by.md) | [Результат](../research/close-by-results.md) · [Тест](../../experiments/python/test_close_by.py) | Смена основной стороны сохраняет сумму пары | Две подтверждённые стороны и остатки в истории |
| AUD-014 | [40](../tasks/TASK-040-role.md) | [Результат](../research/role-results.md) · [Тест](../../experiments/python/test_role_lab.py) | Роли и разные моменты членства разделены | Подтвердить основной режим группировки |
| AUD-015 | [34](../tasks/TASK-034-audit-math.md) | [Результат](../research/audit-math-results.md) · [Тест](../../experiments/python/test_audit_math.py) | При нулевой длительности учтён убыток 101 | Реальный порядок внутри миллисекунды |
| AUD-016 | [34](../tasks/TASK-034-audit-math.md) | [Результат](../research/audit-math-results.md) · [Тест](../../experiments/python/test_audit_math.py) | Старая цена не заполняет разрыв | Независимо проверенный срок актуальности |
| AUD-017 | [34](../tasks/TASK-034-audit-math.md) | [Результат](../research/audit-math-results.md) · [Тест](../../experiments/python/test_audit_math.py) | Отдельные базы 1 000 и 900 при изменении +85 | Правило назначения капитала в рабочей сводке |
| AUD-018 | [34](../tasks/TASK-034-audit-math.md) | [Результат](../research/audit-math-results.md) · [Тест](../../experiments/python/test_audit_math.py) | Известен итог при неизвестном времени возврата | Контроль источников каждого класса исходов |
| AUD-019 | [34](../tasks/TASK-034-audit-math.md) | [Результат](../research/audit-math-results.md) · [Тест](../../experiments/python/test_audit_math.py) | Неотрицательная точка исключена из возврата из убытка | Отдельная выборка реальных наблюдений |
| AUD-020 | [41](../tasks/TASK-041-study-cut.md) | [Результат](../research/study-cut-results.md) · [Тест](../../experiments/python/test_study_cut.py) | Январская оценка 1/2 сохранена | Исторический состав и фактическое время доступа |
| AUD-021 | [42](../tasks/TASK-042-match-window.md) | [Результат](../research/match-window-results.md) · [Тест](../../experiments/python/test_match_window.py) | Открытая граница не даёт подтверждения пары | Подтверждённое покрытие импортированных отчётов |
| AUD-022 | [43](../tasks/TASK-043-share.md) | [Результат](../research/share-results.md) · [Тест](../../experiments/python/test_share_lab.py) | Разность двух файлов раскрывает −731,29 | Утвердить политику выдачи и проверки прошлых файлов |
| AUD-023 | [44](../tasks/TASK-044-load-gate.md) | [Результат](../research/load-gate-results.md) · [Тест](../../experiments/python/test_load_gate.py) | Пауза 4 с отклонена при низком P99 | Согласовать профиль и провести живые парные серии |

Дополнительная локальная проверка [WARM-09](../research/fence-restart-results.md) расширила AUD-003 на отказ диспетчера в изолированных процессах без MT5.

## Следующий этап

По [дорожной карте](../../ROADMAP.md) можно продолжить проектирование сценариев интерактивного прототипа на синтетике. Ограничения сохраняются в интерфейсе. Переход на реальные данные, утверждение архитектуры и промышленная разработка остаются за пределами этого этапа.
