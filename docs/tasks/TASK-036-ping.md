# TASK-036 · Скрытые задержки и показания пинга

## Результат

Done · локальная проверка [AUD-009](../audits/dialog-014.md), FR-LAT-003/004, NFR-CALC-003, TEST-LAT-001. [LAT-02](../research/ping-results.md) и [Latency Lab](../../experiments/preview/TradeScope-Latency.html) показывают доступность времени ответа с разными источниками.

## Границы

Два запуска изолированного MT5 B с инвесторским доступом, повторный анализ архива MQ-01 и синтетические часы. Без отправки торговых запросов, вмешательства в сеть и доступа к VPS. Основной риск — приписать показаниям терминала время пробы или время ответа другой программы.

## Критерии завершения

- [x] Сверены документация и фактические чтения. Отмечены паузы и смена сеанса.
- [x] 100 одинаковых значений не дают числа сетевых проб. Повторы доставки и повторы показаний разделены.
- [x] По истории оба результата равны 5 мс. По данным отправителя видна разница в секунду, причина не определяется.
- [x] Проверены несовместимые метки и неопределённые пороги. Разделены архивные, новые и синтетические измерения.

## Проверки

| Команда | Условия и результат |
|---|---|
| MetaEditor64 /compile и run-ping-read.ps1 | PingRead, X64, без ошибок и предупреждений, 2 × 100 чтений |
| ping_lab.py с --mq и compare.py | Два новых файла, контрольная серия и архив журнала A. Сверены все 72 ответа и локальные строки |
| `python -m unittest discover -s experiments/python -p test_ping_lab.py` | 15/15 |
| `python -m unittest discover -s experiments/python -p test_latency_lab.py` | 10/10 |
| `python experiments/python/latency_preview.py` и `node experiments/web/verify-latency.cjs` | Автономный HTML, Edge 159.0.4402.72, две темы и два языка при ширине 360 и 1 440 |

## Передача

В experiments добавлены mql5/PingRead.mq5, run-ping-read.ps1, python/ping_lab.py, python/test_ping_lab.py, python/latency_preview.py, web/latency.html, web/verify-latency.cjs, preview/TradeScope-Latency.html. Обновлены python/latency_lab.py, python/latency_cases.py, python/offline_preview.py, python/test_offline_preview.py и README.md. Для прежних страниц в распределении порогов остаётся только доля. Идентификаторы неопределённых случаев не экспортируются.

В docs обновлены разделы 03, 12, 17, 20 и 21, execution-latency.md, metric-catalog.md, technical-experiments.md, добавлены ping-results.md и эта задача. Актуальны [статус](../../PROJECT_STATUS.md) и [история](../../CHANGELOG.md). Следующая проверка — AUD-002. Для продакшена остаются ограничения из LAT-02.
