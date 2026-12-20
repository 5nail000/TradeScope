# TASK-034 · Исправления математических примеров

## Результат

Done · локальная проверка [AUD-011/012 и AUD-015–019](../audits/dialog-014.md). [MATH-01](../research/audit-math-results.md) и [Risk Lab](../../experiments/preview/TradeScope-Risk.html) показывают, как меняется результат после учёта промежуточного состояния.

## Границы

Синтетические позиции, фиксированный контракт, точные десятичные значения, порядок событий на входе подтверждён. Без реальной торговли и подключения к MT5. Зависимости от реальных источников остаются в POC-003/007/010.

## Критерии завершения

- [x] Сохранены промежуточные максимумы и синхронные вклады, включая нулевую длительность.
- [x] При недостаточном покрытии не публикуется полный экстремум. Повтор старой цены после восстановления не закрывает пробел.
- [x] Разделены две базы доходности, единицы MAE и независимые исходы после порога.
- [x] Перепроверены 250 траекторий, окна и повторная загрузка снимков. Обновлены версии методов и двуязычная демонстрация.

## Проверки

| Команда из корня | Условия и результат |
|---|---|
| `python -m unittest discover -s experiments/python -p test_audit_math.py` | 12/12 синтетических тестов |
| `python experiments/python/risk_preview.py` | Автономный файл с шестью режимами |
| `node experiments/web/verify-risk.cjs` | Локальный Playwright и Edge 159.0.4402.72, проверка офлайн прошла, включая просадку 519 после исправления |

## Передача

- В experiments/python изменены basket_cases.py, basket_lab.py, basket_restart.py, restart_cases.py, risk_window.py, recovery_lab.py, evidence.py, metric_boundaries.py и тесты test_audit_math.py, test_basket_lab.py, test_basket_restart.py, test_grid_properties.py, test_recovery_lab.py.
- В experiments обновлены web/risk.html, web/verify-risk.cjs и preview/TradeScope-Risk.html.
- В docs/analytics обновлены financial-model.md, grid-analytics.md, mae-mfe.md, metric-catalog.md, portfolio-analytics.md, recovery-analysis.md. В docs/research обновлены grid-results.md, restart-results.md, recovery-study-results.md и audit-math-results.md. Сверены раздел 20, задача, [статус](../../PROJECT_STATUS.md) и история.
- Далее закрыть неопределённость покрытия источников и обработки исправленных операций до фиксации схемы хранения.
