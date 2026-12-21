# Каталог расчётов · выпуск 4

Проект · Dialog 008 · [Индекс](../specification/00-index.md) · [Качество](../specification/13-data-quality.md) · [Словарь](../specification/21-data-dictionary.md)

Ниже приведены версии определений для проверки. Изменение единиц, опоры, границы измерения, отсева или знака требует новой версии. Для воспроизведения указываются срез данных, время расчёта, календарь и состав выборки. Метрики с разными источниками или методами не склеиваются в одну серию без отдельного проверенного правила.

| ID версии | Единица и направление | Уровень и охват | Проверка |
|---|---|---|---|
| posted-usd-v2 | USD, плюс — прибыль | Проведённые компоненты с учётом отмен, начислений и возмещений | [Денежная модель](financial-model.md) · [POST-02](../research/archive-results.md) |
| booked-decline-v1 | USD, снижение отрицательно | Накопленные проводки на границах миллисекунд MT5 | [Денежная модель](financial-model.md#booked-decline) · [HISTORY-72](../research/history-booked-decline-results.md) |
| account-drawdown-v1 | Валюта счёта, падение положительное | Balance и Equity до и после поправки на потоки | [Период](financial-model.md) |
| period-value-v1 | Валюта счёта, плюс — рост | Проведённое и изменение открытой оценки в периоде | [День](financial-model.md) |
| LAB-linear-v1 | Валюта прибыли и USD | Открытый линейный остаток с подтверждёнными входами | [Деньги](../research/money-results.md) |
| vwap-v1 | Цена, объём в лотах | Активные исполнения одного ордера | [Цена](execution-quality.md) |
| tca-side-v1 | Цена, плюс — ухудшение | Одна сторона, одна опора и источник | [Издержки](transaction-costs.md) |
| rejects-v1 | Количество, доля от 0 до 1 | Уникальные подтверждённые запросы | [Отказы](execution-quality.md) |
| setup-fill-v1 | мс, больше — дольше | Регистрация рыночного ордера и его исполнения | [Интервалы](execution-latency.md) |
| call-reply-v1 | мс, больше — дольше | Подтверждённые внешние границы одного запроса | [Интервалы](execution-latency.md) |
| ping-read-v1 | мкс при чтении, мс на экране | Один терминал за один сеанс, распределение по чтениям | [Показания](execution-latency.md) · [LAT-02](../research/ping-results.md) |
| stop-observed-v1 | мс, больше — дольше | Первая подходящая котировка и связанная сделка | [Пробой](breakout-execution.md) |
| shift-lab-v1 | мс, доли и число окон | Учебное правило сдвига сопоставимой серии | [Сдвиг](execution-degradation.md) |
| position-path-v1 | Валюта счёта, плюс — прибыль | Вся позиция, проведённые суммы и открытый остаток | [Путь](position-lifecycle.md) |
| excursion-v2 | Цена, пункты или валюта счёта, величина экстремума | Участок с доказанной базой, финансовый путь отдельно | [MAE и MFE](mae-mfe.md) |
| underwater-step-v1 | мс и доля длительности | От первого входа до закрытия или отсечки | [Время в убытке](underwater-analysis.md) |
| capture-net-v1 | Доля и валюта счёта | Закрытые позиции с положительным пиком | [Удержание](profit-capture.md) |
| deployment-slice-v1 | Периоды фактического применения | Жизнь позиции и границы назначений | [Версии](version-comparison.md) |
| match-lab-v1 | Количество, мс, цена, лоты, валюта счёта | Малые сопоставимые выборки реальных и тестовых операций | [Тестер](backtest-comparison.md) |
| recovery-cif-v2 | Доля, мс | Первое достижение порога и конкурирующие исходы | [Восстановление](recovery-analysis.md) |
| exit-replay-v1 | Пункты, мс | Первое подходящее наблюдение до выхода | [Чувствительность](exit-sensitivity.md) |
| basket-cycle-v1 | Цикл, начало и конец | Счёт, владелец, Magic, символ, направление, разметка | [Разделение](basket-reconstruction.md) |
| grid-path-v2 | Лоты, цена и валюта счёта | Цикл и все связанные проводки | [Сетка](grid-analytics.md) |
| sync-portfolio-v2 | Валюта счёта, плюс — вклад в падение | Совпадающие границы пика и дна портфеля | [Портфель](portfolio-analytics.md) |

## Реестр идентификаторов

Стабильный ID обозначает показатель или явно названный набор полей. Код метода указывает версию формулы из таблицы выше. Для пересчёта хранить оба значения. Контрольный пример связан с областью показателя и не заменяет проверку всех вариантов формулы.

| ID | Назначение | Версия метода | Пример |
|---|---|---|---|
| MET-DASH-001 | Чистые проводки | posted-usd-v2 | [TEST-DASH-001](../specification/20-traceability.md#test-dash-001) |
| MET-DASH-002 | Изменение переоценки | period-value-v1 | [TEST-DASH-001](../specification/20-traceability.md#test-dash-001) |
| MET-DASH-003 | Расхождение с Equity | period-value-v1 | [TEST-DASH-001](../specification/20-traceability.md#test-dash-001) |
| MET-DASH-004 | Совокупный вклад за период | period-value-v1 | [TEST-DASH-001](../specification/20-traceability.md#test-dash-001) |
| MET-DASH-005 | Денежные просадки Balance и Equity | account-drawdown-v1 | [TEST-DASH-001](../specification/20-traceability.md#test-dash-001) |
| MET-DASH-006 | Наблюдаемое снижение по проводкам | booked-decline-v1 | [TEST-DASH-001](../specification/20-traceability.md#test-dash-001) |
| MET-POS-001 | Валовая оценка остатка | LAB-linear-v1 | [TEST-POS-001](../specification/20-traceability.md#test-pos-001) |
| MET-POS-002 | Проведённое и открытое за жизнь позиции | position-path-v1 | [TEST-POS-001](../specification/20-traceability.md#test-pos-001) |
| MET-MAE-001 | MAE в цене и пунктах | excursion-v2 | [TEST-MAE-001](../specification/20-traceability.md#test-mae-001) |
| MET-MAE-002 | MFE в цене и пунктах | excursion-v2 | [TEST-MAE-001](../specification/20-traceability.md#test-mae-001) |
| MET-MAE-003 | Денежный убыток от входа | excursion-v2 | [TEST-MAE-001](../specification/20-traceability.md#test-mae-001) |
| MET-MAE-004 | Падение от предшествующего пика | excursion-v2 | [TEST-MAE-001](../specification/20-traceability.md#test-mae-001) |
| MET-MAE-005 | Длительность и доля времени в убытке | underwater-step-v1 | [TEST-MAE-001](../specification/20-traceability.md#test-mae-001) |
| MET-MAE-006 | Длительность эпизода и восстановление | underwater-step-v1 | [TEST-MAE-001](../specification/20-traceability.md#test-mae-001) |
| MET-MAE-007 | Удержанная доля прибыли | capture-net-v1 | [TEST-MAE-001](../specification/20-traceability.md#test-mae-001) |
| MET-MAE-008 | Упущенная часть от пика | capture-net-v1 | [TEST-MAE-001](../specification/20-traceability.md#test-mae-001) |
| MET-LAT-001 | Время до первого исполнения | setup-fill-v1 | [TEST-LAT-001](../specification/20-traceability.md#test-lat-001) |
| MET-LAT-002 | Подтверждённое время от отправки до ответа | call-reply-v1 | [TEST-LAT-001](../specification/20-traceability.md#test-lat-001) |
| MET-LAT-003 | Профиль и сдвиг по окнам | shift-lab-v1 | [TEST-LAT-002](../specification/20-traceability.md#test-lat-002) |
| MET-LAT-004 | Время до полного исполнения | setup-fill-v1 | [TEST-EXEC-001](../specification/20-traceability.md#test-exec-001) |
| MET-LAT-005 | Интервал между первым и последним исполнениями | setup-fill-v1 | [TEST-EXEC-001](../specification/20-traceability.md#test-exec-001) |
| MET-LAT-006 | Завершение ордера | setup-fill-v1 | [TEST-EXEC-001](../specification/20-traceability.md#test-exec-001) |
| MET-LAT-007 | Наблюдаемый интервал пробоя | stop-observed-v1 | [TEST-LAT-003](../specification/20-traceability.md#test-lat-003) |
| MET-LAT-008 | Последнее показание пинга, давность чтения и P50/P95 по чтениям | ping-read-v1 | [TEST-LAT-001](../specification/20-traceability.md#test-lat-001) |
| MET-EXEC-001 | Средняя цена исполнений | vwap-v1 | [TEST-EXEC-001](../specification/20-traceability.md#test-exec-001) |
| MET-EXEC-002 | Ухудшение цены и компоненты | tca-side-v1 | [TEST-EXEC-001](../specification/20-traceability.md#test-exec-001) |
| MET-EXEC-003 | Спред в точке наблюдения | tca-side-v1 | [TEST-EXEC-001](../specification/20-traceability.md#test-exec-001) |
| MET-EXEC-004 | Число и доля отказов | rejects-v1 | [TEST-EXEC-001](../specification/20-traceability.md#test-exec-001) |
| MET-GRID-001 | Состав и длительность цикла | basket-cycle-v1 | [TEST-GRID-001](../specification/20-traceability.md#test-grid-001) |
| MET-GRID-002 | Пиковая глубина и валовый объём | grid-path-v2 | [TEST-GRID-001](../specification/20-traceability.md#test-grid-001) |
| MET-GRID-003 | Синхронный путь корзины и экстремумы | grid-path-v2 | [TEST-GRID-001](../specification/20-traceability.md#test-grid-001) |
| MET-GRID-004 | Средняя цена и безубыточность | grid-path-v2 | [TEST-GRID-001](../specification/20-traceability.md#test-grid-001) |
| MET-GRID-005 | Диапазон закрытий | grid-path-v2 | [TEST-GRID-001](../specification/20-traceability.md#test-grid-001) |
| MET-PORT-001 | Максимальная просадка портфеля | sync-portfolio-v2 | [TEST-GRID-001](../specification/20-traceability.md#test-grid-001) |
| MET-PORT-002 | Вклад советника в падение | sync-portfolio-v2 | [TEST-GRID-001](../specification/20-traceability.md#test-grid-001) |
| MET-PORT-003 | Экспозиция и одновременная активность | sync-portfolio-v2 | [TEST-GRID-001](../specification/20-traceability.md#test-grid-001) |
| MET-PORT-004 | Корреляция синхронных изменений | sync-portfolio-v2 | [TEST-GRID-001](../specification/20-traceability.md#test-grid-001) |
| MET-PORT-005 | Виртуальная Equity и доходность относительно двух баз | sync-portfolio-v2 | [TEST-GRID-001](../specification/20-traceability.md#test-grid-001) |
| MET-STUDY-001 | Накопленная доля исхода | recovery-cif-v2 | [TEST-RECOVERY-001](../specification/20-traceability.md#test-recovery-001) |
| MET-STUDY-002 | Условный выход в пунктах | exit-replay-v1 | [TEST-RECOVERY-001](../specification/20-traceability.md#test-recovery-001) |
| MET-VER-001 | Состав периодов сопровождения | deployment-slice-v1 | [TEST-VER-001](../specification/20-traceability.md#test-ver-001) |
| MET-MATCH-001 | Пары, расхождения и инверсии | match-lab-v1 | [TEST-MATCH-001](../specification/20-traceability.md#test-match-001) |

## Общее правило публикации

- Интервал отчёта включает начало и исключает конец. Принадлежность операции к периоду определяется отдельным полем каждой метрики. Экран показывает границу актуальности.
- В расчёте используются неокруглённые десятичные значения с указанием масштаба. В учебной модели USD отображается с двумя знаками, ROUND_HALF_UP. Объём и котировка показываются с точностью спецификации. Для средних сохраняются числитель и знаменатель, повторное округление промежуточных строк исключено.
- Доли вычисляются до форматирования. На экране проценты до одного десятичного знака вместе с числителем и знаменателем. При нулевом знаменателе результат недоступен. Исходная точность определяет возможное разрешение интервала. Порог проверяется до округления.
- При отсутствии данных сообщить причину и доступную часть. Различать отсутствие события, неизвестное количество и измеренный ноль. Переход к деталям показывает состав расчёта и исключения.

Эксперименты в experiments/python служат контрольными реализациями. Выбор основной БД, алгоритмов для других режимов контрактов и рабочих порогов остаётся открытым.
