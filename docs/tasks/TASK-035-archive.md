# TASK-035 · Сверка после перезапуска и отмены

## Результат

Done · локальная проверка [AUD-004/005/010](../audits/dialog-014.md). [WIRE-03, CHECK-02 и POST-02](../research/archive-results.md) для TEST-REL-001, TEST-DATA-001 и TEST-DASH-001. Владелец может сравнить исходный и исправленный срезы в [Coverage Lab](../../experiments/preview/TradeScope-Coverage.html).

## Границы

Только синтетические записи и отдельные контрольные наборы. Риски — смешение времени разных сеансов, общий пропуск в двух выгрузках, повторное списание и ложная актуальность старого среза. Без торговых вызовов, доступа к MT5, реальным выпискам или VPS.

## Критерии завершения

- [x] Сигнал X и запоздалый сигнал Y не закрывают пропуск Y. При частичном восстановлении известен остаток.
- [x] Неполная группа и общая потеря противоположных сумм обнаружены. Изменение внутренней точки требует пересчёта.
- [x] Перестановка, повтор и запоздалая правка не умножают комиссию. Итог при споре недоступен.
- [x] Восстановлены прежние данные по идентификатору, сохранены связи с версией. Сверены примеры RU и EN.

## Проверки

| Команда из корня | Условия и результат |
|---|---|
| `python -m unittest discover -s experiments/python -p test_archive_lab.py` | 7/7, включая повторное открытие файлов |
| `python -m unittest discover -s experiments/python -p test_statement_lab.py` | 8/8, включая 24 варианта с повторами и два дня |
| `python experiments/python/coverage_preview.py` | Автономный HTML, 6 состояний |
| `node experiments/web/verify-coverage.cjs` | Локальный Playwright, Edge 159.0.4402.72 офлайн, 48 состояний на двух ширинах в двух темах и языках |

## Передача

- В experiments/python изменены protocol_lab.py, continuity_lab.py, history_projection.py и test_document_checks.py. Добавлены stream_lab.py, archive_lab.py, statement_lab.py, coverage_preview.py, test_archive_lab.py, test_statement_lab.py.
- В experiments добавлены web/coverage.html, web/verify-coverage.cjs, preview/TradeScope-Coverage.html и обновлён README.md.
- Документы — разделы 08, 09, 11, 13, 14, 17, 20 и 21, financial-model.md, metric-catalog.md, archive-results.md, задача, [статус](../../PROJECT_STATUS.md) и история.
- Далее проверить AUD-009 на известных границах времени запроса, свежести замеров пинга и независимых шкалах времени. Допуск в рабочее окружение не выдан.
