# TASK-079 · Размер вспомогательного пакета и переполнение

[Статус](../../PROJECT_STATUS.md) · [Результаты BURST-04](../research/burst-chunk-results.md) · [Команды](../../experiments/README.md#burst-04)

## Результат

Dialog 005 · Done для синтетической части [POC-004](../research/technical-experiments.md#poc-004) и [POC-006](../research/technical-experiments.md#poc-006). При одинаковых 128 КиБ полезных данных сравнили части по 64, 16 и 4 КиБ с отдельным учётом заголовков, подтверждений и повторов. Связанные требования NFR-REL-001–003. [ADR-006](../architecture/adr/ADR-006-delivery.md) остаётся предложением.

## Границы

Четыре профиля, три размера и два исхода задержки ответа. Только синтетика и временные базы SQLite. Лимит активных тел 256 КиБ. В отличие от BURST-03 здесь заголовок каждого пакета добавляется к указанному полезному объёму. Работа сети, MT5, VPS, потребление памяти и диска не проверялись.

## Критерии завершения

- [x] Во всех 24 запусках исходная последовательность деталей одинакова. У занятого пакета сохранились номер и тело. Дошли 72/72 сообщения о состоянии.
- [x] Измерены отправки, байты деталей, заголовки и сформированные ответы. В 12 аварийных запусках точно один повтор на запуск.
- [x] Сверены номера дополнительных потерь и изменения SL с учётом повторных поступлений. Два исхода задержки дали одинаковые результаты во всех 12 парах.
- [x] История восстановила доступные операции без удвоения. Невосстановимые события учтены отдельно. Показаны ограничения вывода о размере пакета.

## Проверки

| Команда | Условия и результат |
|---|---|
| python experiments/python/burst_chunks.py | Windows, все 24 запуска. В смешанной серии с занятым пакетом деталей потери от переполнения 533, 210, 128 |
| python -m unittest discover -s experiments/python -p test_burst_chunks.py -v | 7/7 проверок |
| python -m unittest discover -s experiments/python | На Windows 628/628 за 126,775 с |
| python experiments/python/document_checks.py и git diff --check | Дополнительно проверены новые файлы, ссылки, ID, секреты и пробелы |

## Передача

Добавлены experiments/python/burst_chunks.py, experiments/python/test_burst_chunks.py, docs/research/burst-chunk-results.md и эта задача. Обновлены experiments/python/burst_parallel.py, experiments/README.md, docs/research/burst-parallel-results.md, docs/research/technical-experiments.md, docs/research/dialog-005-gates.md, docs/specification/20-traceability.md, PROJECT_STATUS.md и CHANGELOG.md.

Далее проверить точные повторы до постановки в очередь, включая конфликт содержимого и отказ приёма оригинала. Рабочий допуск не рассматривался.
