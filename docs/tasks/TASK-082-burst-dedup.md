# TASK-082 · Точные повторы при заполнении очереди

[Статус](../../PROJECT_STATUS.md) · [Результаты BURST-05](../research/burst-dedup-results.md) · [Команды](../../experiments/README.md#burst-05)

## Результат

Dialog 005 · Done для синтетической проверки повторов [POC-006](../research/technical-experiments.md#poc-006). Приём уже подтверждённого наблюдения отделён от повторной отправки неподтверждённого пакета. Решения по ADR-006 не принимались.

## Границы

Один писатель и один сеанс модели BURST-02, временные SQLite. В этом опыте открываются заново базы. Нет завершения процесса во время записи, подключения к сети, работы с MT5 или VPS. Общая стоимость хранения индекса ещё не измерена.

## Критерии завершения

- [x] Сверены идентификаторы поступлений и потерянных изменений SL в шести сценариях. У разных номеров могут совпадать данные.
- [x] Повтор после отказа получает шанс записи. Конфликт содержимого зарегистрирован. Ошибка записи индекса откатывает и пакет.
- [x] После потери ответа переданы те же байты. Суммы 256 позиций после сверки совпали с эталоном.

## Проверки

| Команда | Условия и результат |
|---|---|
| python experiments/python/burst_dedup_report.py | Шесть сценариев на Windows. В пяти нет дополнительных пропусков, в одном 259 |
| python -m unittest discover -s experiments/python -p test_burst_dedup.py -v | 8/8 |
| python -m unittest discover -s experiments/python | Первый прогон обнаружил две ссылки без устойчивого якоря в параллельно добавленном обзоре. После исправления ссылок и добавления проверки MT5 Guide на Windows пройдено 637/637 за 115,245 с |
| python experiments/python/document_checks.py и git diff --check | Дополнительно сверяются ссылки, MT5G-ID, пробелы и новые файлы |

## Передача

Под experiments добавлены python/burst_dedup.py, python/burst_dedup_report.py и python/test_burst_dedup.py. Изменены python/burst_buffer.py и README.md. Добавлены эта задача и docs/research/burst-dedup-results.md. Обновлены docs/research/burst-chunk-results.md, docs/research/technical-experiments.md, docs/research/dialog-005-gates.md, docs/research/mt5-guide.md, PROJECT_STATUS.md и CHANGELOG.md.

Далее проверить ограниченный индекс при повторе старых записей, измерить стоимость хранения и защитить неподтверждённые пакеты.
