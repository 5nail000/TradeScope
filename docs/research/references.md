# Источники и пределы применимости

[Обзор](initial-architecture-review.md) · [Доступность данных](mql5-limitations.md) · [Протоколы](technical-experiments.md) · [Индекс](../specification/00-index.md)

Подборка от 18.12.2026 по результатам Dialog 001 и 004, дополнена 19.12.2026 в Dialog 005. Номера используются в обзоре, требованиях и матрице доступности. Для эксперимента дополнительно фиксируем дату, сборку терминала и режим счёта. Материалы сообщества служат основанием для гипотез.

## Официальная документация MetaQuotes

| ID | Источник | Что можно проверить |
|---|---|---|
| S01 | [События терминала](https://www.mql5.com/ru/docs/runtime/event_fire), [OnTradeTransaction](https://www.mql5.com/ru/docs/event_handlers/ontradetransaction), [типы транзакций](https://www.mql5.com/ru/docs/constants/tradingconstants/enum_trade_transaction_type) | Источники событий, очередь, порядок и особое значение изменения позиции |
| S02 | [MqlTradeRequest](https://www.mql5.com/ru/docs/constants/structures/mqltraderequest), [MqlTradeResult](https://www.mql5.com/ru/docs/constants/structures/mqltraderesult), [учебник](https://www.mql5.com/ru/book/automation/experts/experts_ontradetransaction) | Необязательность цены в Market Execution, область действия request_id, содержимое события |
| S03 | [Ордера](https://www.mql5.com/ru/docs/constants/tradingconstants/orderproperties), [сделки](https://www.mql5.com/ru/docs/constants/tradingconstants/dealproperties), [позиции](https://www.mql5.com/ru/docs/constants/tradingconstants/positionproperties) | Связи объектов, времена, SL/TP, финансовые поля и отмены |
| S04 | [HistorySelect](https://www.mql5.com/ru/docs/trading/historyselect), [HistorySelectByPosition](https://www.mql5.com/ru/docs/trading/historyselectbyposition) | Выборка истории по серверному времени и позиции |
| S05 | [OnTick](https://www.mql5.com/ru/docs/event_handlers/ontick), [OnTimer](https://www.mql5.com/ru/docs/event_handlers/ontimer), [WebRequest](https://www.mql5.com/ru/docs/network/webrequest) | События графика, последовательная обработка, синхронный HTTP и ограничения тестера |
| S06 | [CopyTicks](https://www.mql5.com/ru/docs/series/copyticks), [CopyTicksRange](https://www.mql5.com/ru/docs/series/copyticksrange), [MqlTick](https://www.mql5.com/ru/docs/constants/structures/mqltick) | Ожидание синхронизации, границы окна, ошибки, поля тика |
| S07 | [SymbolSelect](https://www.mql5.com/ru/docs/marketinformation/symbolselect), [SymbolIsSynchronized](https://www.mql5.com/ru/docs/marketinformation/symbolissynchronized) | Изменение Market Watch и проверка синхронизации |
| S08 | [Правила хостинга](https://www.mql5.com/ru/vps/rules), [миграция](https://www.metatrader5.com/ru/terminal/help/virtual_hosting/virtual_hosting_migration), [FileOpen](https://www.mql5.com/ru/docs/files/fileopen) | Ограничения VPS, разрешения, перенос окружения и файловая песочница |
| S09 | [Журнал виртуальной платформы](https://www.metatrader5.com/ru/terminal/help/virtual_hosting/virtual_hosting_terminal), [авторизация MT5](https://www.metatrader5.com/ru/terminal/help/startworking/authorization) | Ручной запрос журналов и инвесторский доступ |
| S10 | [Состояние терминала](https://www.mql5.com/ru/docs/constants/environment_state/terminalstatus), [время терминала и сервера](https://www.mql5.com/ru/book/common/timing/timing_local_server), [время GMT](https://www.mql5.com/ru/book/common/timing/timing_gmt) | Последний пинг в микросекундах, источники времени и ограничения локальных часов |
| S11 | [Торговые принципы](https://www.metatrader5.com/ru/terminal/help/trading/general_concept), [OrderCalcProfit](https://www.mql5.com/ru/docs/trading/ordercalcprofit), [моделирование задержки в тестере](https://www.metatrader5.com/ru/terminal/help/algotrading/testing) | Сторона цены, условия активации, текущее окружение расчёта и отличие тестера |

## Концепция и гипотезы

- **S12.** [Статья MQL5 № 22998](https://www.mql5.com/ru/articles/22998) различает собственный торговый запрос и пассивную оценку после события. Применима идея разделения методов. Активные сделки исключены из агента.
- **S13.** [Обсуждение файлов VPS, сообщение № 480 за 2016 год](https://www.mql5.com/ru/forum/37453/page48) и [пример времени операции в журнале](https://www.mql5.com/en/forum/59387) требуют воспроизведения на текущем стенде в POC-005 и POC-015.
- **S14.** Функциональный ориентир владельца — [MT5-Trading-Dashboard-2](https://github.com/5nail000/MT5-Trading-Dashboard-2). Изучены [главная страница](https://github.com/5nail000/MT5-Trading-Dashboard-2/blob/main/dashboard-next/src/app/page.tsx), [результаты по Magic и группам](https://github.com/5nail000/MT5-Trading-Dashboard-2/blob/main/dashboard-next/src/components/MainResults.tsx) и [панель навигации](https://github.com/5nail000/MT5-Trading-Dashboard-2/blob/main/dashboard-next/src/components/SidePanel.tsx). Ссылки ведут на изменяемую ветку main. Референс не запускался.
- **S15.** [Введение в конкурирующие события](https://pmc.ncbi.nlm.nih.gov/articles/PMC4741409/) — методическая основа для обсуждения вероятности восстановления. Для торговой выборки потребуется отдельная проверка допущений.

## Технические ориентиры

- **S16.** [PostgreSQL NUMERIC](https://www.postgresql.org/docs/current/datatype-numeric.html) и [ограничения целостности](https://www.postgresql.org/docs/current/ddl-constraints.html) для выбора типов и ключей.
- **S17.** [Возможности FastAPI](https://fastapi.tiangolo.com/features/), [Caddy как служба Windows](https://caddyserver.com/docs/running) и [OWASP REST Security](https://cheatsheetseries.owasp.org/cheatsheets/REST_Security_Cheat_Sheet.html) для проектирования API и эксплуатации.

## Дополнительная проверка платформы · Dialog 004

| ID | Первичный источник | Граница проверенного |
|---|---|---|
| S18 | [Структура MqlTradeTransaction](https://www.mql5.com/ru/docs/constants/structures/mqltradetransaction), [пример двух EA в учебнике](https://www.mql5.com/ru/book/automation/experts/experts_ontradetransaction) | В опыте с OrderSendTransaction1 и TradeTransactions второй EA получает также REQUEST. Состав полей зависит от типа транзакции. Пример не доказывает полноту наблюдения с другого терминала. |
| S19 | [OrderSend](https://www.mql5.com/ru/docs/trading/ordersend), [OrderSendAsync](https://www.mql5.com/ru/docs/trading/ordersendasync) | Ответ на синхронный вызов может предшествовать сделкам. Возврат из асинхронного вызова сам по себе не подтверждает приём сервером. |
| S20 | [Выпуск MT5 build 842, п. 4, 25.07.2013](https://www.metatrader5.com/ru/releasenotes/terminal/842), [журналы терминала](https://www.metatrader5.com/ru/terminal/help/start_advanced/journal) | MetaQuotes привела пример `done in … ms` для успешного запроса. Для журнала локальной платформы время строки привязано к часовому поясу компьютера. Границы интервала, формат и время при удалённом просмотре требуют POC-015. |
| S21 | [GetMicrosecondCount](https://www.mql5.com/ru/docs/common/getmicrosecondcount), [GetTickCount64](https://www.mql5.com/ru/docs/common/gettickcount64), [TimeCurrent](https://www.mql5.com/ru/docs/dateandtime/timecurrent), [TimeTradeServer](https://www.mql5.com/ru/docs/dateandtime/timetradeserver), [TimeGMTOffset](https://www.mql5.com/ru/docs/dateandtime/timegmtoffset) | Разные начала отсчёта и разрешения. Последняя котировка, оценка текущего времени сервера и смещение часов компьютера решают разные задачи. |
| S22 | [Выборка истории](https://www.mql5.com/ru/book/automation/experts/experts_history_select), [изменения объёма позиции](https://www.mql5.com/ru/book/automation/experts/experts_position_properties) | Обе границы выборки включены, ордера отбираются по времени завершения. При Close By у выборки по встречной позиции есть ограничение. Изменение SL/TP не следует датировать по времени изменения объёма. |
| S23 | [PositionSelect](https://www.mql5.com/ru/docs/trading/positionselect), [PositionGetTicket](https://www.mql5.com/ru/docs/trading/positiongetticket), [PositionSelectByTicket](https://www.mql5.com/ru/docs/trading/positionselectbyticket) | На Hedging выбор по символу возвращает позицию с минимальным тикетом. Для снимка нескольких позиций нужны перечисление и актуализация выбора. |
| S24 | [Сведения о счёте](https://www.mql5.com/ru/docs/constants/environment_state/accountinformation), [параметры инструмента](https://www.mql5.com/ru/docs/constants/environment_state/marketinfoconstants), [свойства программы](https://www.mql5.com/ru/docs/constants/environment_state/mql5_programm_info) | Режим счёта, денежные показатели, спецификация и память программы. Текущие свойства сами по себе не задают исторический ряд. |
| S25 | [Отчёт тестирования](https://www.metatrader5.com/ru/terminal/help/algotrading/testing_report), [параметр Report при запуске платформы](https://www.metatrader5.com/ru/terminal/help/start_advanced/start) | Для Report без явного расширения описаны разные форматы по умолчанию для одиночного теста и оптимизации. Структуру конкретного экспорта проверяет POC-012. |
| S26 | [Встречное закрытие позиций](https://www.mql5.com/ru/book/automation/experts/experts_closeby) | В Close By прибыль пары относится к сделке выхода основной позиции. При смене сторон может измениться распределение прибыли между BUY и SELL. В [POS-01](position-results.md) воспроизведены обе очередности. |
