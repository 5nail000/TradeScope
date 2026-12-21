# Лаборатория TradeScope

## HISTORY-90

[Проверка точности](../docs/research/history-precision-results.md) · Из корня проекта выполните `python experiments/python/tickmill_precision.py` для v2 или добавьте `--v1` для самостоятельной проверки v1. Команда читает выгрузку и опубликованную версию SQLite, показывает только счётчики. Сводка offCentGrid считает исходные значения с долями цента. В outsideVolumeFormat отдельно учитываются исполнения, открытые позиции, начальные и оставшиеся объёмы ордеров. Для v1 строки ордеров отсутствуют.

С флагом `--require-exact` код 2 означает, что требуется разбор точности до приведения к выбранным форматам. Код 1 означает ошибку сверки или чтения. Без флага успешная сверка возвращает 0 и сохраняет признак requiresReview в выводе. При ненулевых счётчиках не округляйте исходный файл вручную. Согласованность итогов проверяется отдельно.

## HISTORY-88

[Непрерывное наблюдение](../docs/research/history-observer-recovery-results.md) · В обычной сессии Windows откройте [watch-tickmill.cmd](watch-tickmill.cmd). Нужны единственная выделенная копия H в лаборатории, сохранённый локальный инвесторский доступ и свободный порт 18765. Если H уже запущен, скрипт остановится до подключения. Запуск не закрывает другие процессы.

После проверки счёта в отдельном окне стартует просмотр на 127.0.0.1. Сборщик делает паузу 60 с после обработки. При потере связи в уже проверенном сеансе остаётся последний снимок. При возврате связи заново сверяются полные данные. Если невозможно подтвердить терминал, счёт или права, сбор прекращается. Режим запуска — `--saved-investor --interval 60 --resume --viewer`. Без --resume сохраняется остановка при разрыве.

Ctrl+C в окне сборщика останавливает чтение. Просмотрщик останавливается отдельно тем же сочетанием. После восьми часов для нового сеанса просмотра перезапустите только `python experiments/python/tickmill_session.py --orders` из корня проекта. Закрытие вкладки не останавливает сбор. Сам терминал остаётся открыт. Автозапуск и служба не устанавливаются.

## HISTORY-87

[Результат на демосчёте](../docs/research/history-observer-live-results.md) · Для трёх чтений выделенного H закройте эту копию перед запуском и откройте [observe-tickmill.cmd](observe-tickmill.cmd) в своей сессии Windows. Нужен ранее сохранённый инвесторский доступ. Скрипт использует --saved-investor --interval 20 --cycles 3. Пауза начинается после обработки версии. По окончании API отключается, HTML собирается и сверяется с SQLite. Закройте H, если больше не планируете пользоваться терминалом. Остановка наблюдения не закрывает сам терминал.

Проверка без терминала из корня — `python experiments/python/tickmill_dashboard.py --orders --recent 3`. Число ограничивает количество последних сравнений в SQLite. Вывод содержит счётчики и признаки изменений без денежных сумм и идентификаторов сделок. Попытка без изменений может не создавать новую версию. Сверяйте статус сборщика отдельно.

Для периодического чтения до Ctrl+C в интерактивной сессии используйте `.\.venv\Scripts\python.exe experiments/python/tickmill_capture.py "<путь к H>" --saved-investor --interval 60`. Для просмотра при работающем сборщике — `python experiments/python/tickmill_session.py --orders` в другой консоли. Это локальные процессы на время работы. Режим без --cycles не является установленной службой. Не запускайте второй сборщик для того же каталога.

### Локальная запись инвесторского доступа

Для первоначальной записи в собственном профиле требуется Windows и Python 3.13+. Выполните `.\.venv\Scripts\python.exe experiments/python/tickmill_capture.py "<путь к H>" --save-investor` и введите только инвесторский пароль Tickmill-Demo в защищённой консоли. Эта команда записывает или заменяет локальный файл, не запускает MT5 и не проверяет пароль у брокера. Сбор без --saved-investor по-прежнему запрашивает пароль вручную.

Тестовый пароль хранится **без шифрования** в `private/tickmill/credentials/investor.json`. Весь каталог private исключён из Git. Любой с правом чтения файла видит пароль. Не пересылайте его, не включайте в снимки экрана и резервные копии общего доступа. Сборщик проверяет права Windows на каталог и файл, привязку к пути, исполняемому файлу, серверу и счёту. После обновления терминала нужна новая запись. Владелец рабочего каталога может иметь отдельное право чтения записи служебного пользователя. Для отключения сохранённого доступа владелец записи может удалить investor.json. Файл source.key привязывает историю, его сохраните.

## HISTORY-85

[Проверка двух снимков](../docs/research/history-pair-results.md) · Для разрешённого чтения инвесторской копии H закройте именно эту копию, затем запустите [capture-tickmill.cmd](capture-tickmill.cmd) двойным кликом. Нужны Windows, единственная выделенная H в TradeScopeLab_* в каталоге TEMP и пакет MetaTrader5 в окружении проекта .venv. Введите в консоль только инвесторский пароль Tickmill-Demo. Ввод скрыт. Вручную запускать терминал перед этим не требуется.

Из корня проекта тот же сбор без автоматического открытия браузера можно выполнить командой `.\.venv\Scripts\python.exe experiments/python/tickmill_capture.py "<путь к H>" --pair`. Режимы --pair и --interval взаимоисключающие. После первой выгрузки сборщик ждёт 10 секунд. Каждая выгрузка проходит собственную проверку двумя чтениями. После сверки двух версий одного источника программа отключает API, собирает и проверяет локальный HTML. Закройте копию H после окончания. Если API сообщает о несовпадении режима, проверьте подключение, Hedging и права инвестора. Не переключайте сборщик на торговый доступ.

Для готовой выгрузки v2 без запуска MT5 выполните из корня проекта по порядку

```powershell
python experiments/python/tickmill_dashboard.py --orders --coverage
python experiments/python/tickmill_dashboard.py --orders
python experiments/python/tickmill_dashboard.py --orders --check
node prototype/tests/history-v2-browser.cjs
```

Запускайте браузерный тест с доступными Playwright и Edge при неизменной выгрузке. Для автономной проверки без личных данных используйте `node prototype/tests/history-v2-browser.cjs --fixture`. Если связь оборвалась после первого снимка, его можно проверить теми же командами. Сравнение Equity доступно при наличии двух сопоставимых версий. При сообщении Review required сначала разберите расхождения. Предыдущий опубликованный снимок не заменяется спорной версией.

## PUB-02

Из корня проекта запустите `python experiments/python/publication_process.py`. [Опыт с отдельными процессами](../docs/research/publication-process-results.md) использует временные SQLite в режимах DELETE и WAL. Сравниваются приём по заданному расписанию без фоновой нагрузки и при полном чтении и пересчёте синтетической истории. Один дочерний процесс намеренно завершается с кодом 23 после получения задания. Временные файлы удаляются после проверки. Регрессионный тест из experiments/python — `python -m unittest -v test_publication_lab`.

## PUB-01

Из experiments/python запустить `python -m unittest -v test_publication_lab`. [Пересчёт при поступлении исправления](../docs/research/publication-results.md) использует временную SQLite, отдельные подключения и синтетические входы DATA-01. Терминал и сетевой приёмник не нужны.

[Протоколы](../docs/research/technical-experiments.md) · [Результаты](../docs/research/dialog-005-results.md)

## ADAPT-02

[Результаты](../docs/research/adaptive-hit-results.md) · [Расчёт](python/adaptive_hits.py) · [Проверка](python/adaptive_hits_report.py). Из корня проекта в окружении ADAPT-01 выполнить `.venv/Scripts/python.exe -m unittest discover -s experiments/python -p 'test_adaptive*.py'`. Для повторного замера на трёх уже сохранённых архивах выполнить `.venv/Scripts/python.exe experiments/python/adaptive_hits_report.py`. Перезаписывается только локальный отчёт `private/adaptive/hits.json`. Подключение к терминалу не требуется.

## ADAPT-01

[Условия и результаты](../docs/research/adaptive-excursion-results.md) · [Задача](../docs/tasks/TASK-122-adaptive-excursions.md). Локальный эксперимент по ценовым экстремумам. Из корня в Windows с проектной .venv, Python 3.14 и NumPy 2.5.5. Для тестов не нужны терминал и приватные данные.

```powershell
foreach ($file in 'test_adaptive_excursions.py','test_tick_excursions.py','test_audit_math.py','test_bench_profile.py') {
    .venv/Scripts/python.exe -m unittest discover -s experiments/python -p $file
}
```

Две команды ниже используют уже полученные приватные архивы `private/adaptive/{EURUSD,GBPUSD,USDJPY}.npz`. Результаты замеров перезаписываются в локальные `results.json` и `packed.json`. Повторный запуск MT5 для анализа не нужен.

```powershell
.venv/Scripts/python.exe experiments/python/adaptive_report.py --size 48 --repeats 5
.venv/Scripts/python.exe experiments/python/adaptive_packed.py
```

Сбор уже выполнен через [run-adaptive.ps1](run-adaptive.ps1) в выделенной B, с проверкой [BENCH-01](#bench-01), отдельным пустым графиком и [чтением котировок](python/adaptive_capture.py). Сборщик предназначен только для этого демостенда и периода. При существующем архиве повторный запуск отклоняется. Для самостоятельного сравнения используются [расчёт](python/adaptive_excursions.py), [первый стенд](python/adaptive_report.py) и [упакованные цены](python/adaptive_packed.py).

## HISTORY-35

[Проверка](../docs/research/history-booked-results.md) · синтетический срез без сети. Из корня с Playwright и Edge, при доступном Node.js и Python 3.14 выполните `node prototype/tests/history-day-browser.cjs --preview`. Файл `private/order-demo/TradeScope-Day.html` остаётся вне Git. В дневном обзоре выберите OPEN-BUY. Раскройте «Состав проведённой суммы» и «Проводки выбора». Для комиссии на входе откройте #13020.

## HISTORY-34

[Проверка](../docs/research/history-overlap-results.md) · синтетический срез без сети. Из корня с Playwright и Edge, при доступном Node.js и Python 3.14 выполните `node prototype/tests/history-day-browser.cjs --preview`. Файл `private/order-demo/TradeScope-Day.html` остаётся вне Git. Создайте две группы, включающие LAB-BUY, выберите их и сравнение по группам. Раскройте строку пересечений. Контрольный снимок `private/order-demo/overlap.png` даёт `node prototype/tests/history-open-browser.cjs --preview`.

## HISTORY-33

[Проверка](../docs/research/history-preferences-results.md) · синтетический срез без сети. Из корня с Playwright и Edge, при доступном Node.js и Python 3.14 выполните `node prototype/tests/history-day-browser.cjs --preview`. Файл `private/order-demo/TradeScope-Day.html` остаётся вне Git. В дневной сводке поменяйте язык, период, фильтры и порядок сравнения. Перезагрузите страницу. Кнопка «Сбросить вид» возвращает исходный день снимка, тему и язык.

## HISTORY-32

[Проверка](../docs/research/history-summary-results.md) · синтетический срез без сети. Из корня с Playwright и Edge, при доступном Node.js и Python 3.14 выполните `node prototype/tests/history-day-browser.cjs --preview`. Файл `private/order-demo/TradeScope-Day.html` остаётся вне Git. В дневном обзоре откройте «Отчёт HTML» и выберите «Обобщённая сводка». Для контрольной копии `private/order-demo/TradeScope-Summary.html` выполните `node prototype/tests/history-report-browser.cjs --preview`.

## HISTORY-31

[Проверка](../docs/research/history-report-results.md) · синтетический срез без сети. Из корня с Playwright и Edge, при доступном Node.js и Python 3.14 выполните `node prototype/tests/history-day-browser.cjs --preview`. Файл `private/order-demo/TradeScope-Day.html` остаётся вне Git. Выберите символ OPEN-BUY и «Отчёт HTML». Для автономной проверки и получения примера `private/order-demo/TradeScope-Selection.html` выполните `node prototype/tests/history-report-browser.cjs --preview`. Содержимое примера синтетическое.

## HISTORY-30

[Проверка](../docs/research/history-day-results.md) · синтетический срез без сети. Из корня с Playwright и Edge, при доступном Node.js и Python 3.14 выполните `node prototype/tests/history-day-browser.cjs --preview`. Файл `private/order-demo/TradeScope-Day.html` остаётся вне Git. Сравните «Вчера» и «Сегодня» и нажмите на строку Balance и Equity. Предыдущий пример открытых позиций собирается своей командой.

## HISTORY-29

[Проверка](../docs/research/history-quality-results.md) · синтетический срез без сети. Из корня с Playwright и Edge, при доступном Node.js и Python 3.14 выполните `node prototype/tests/history-open-browser.cjs --preview`. Файл `private/order-demo/TradeScope-Open.html` остаётся вне Git. Выберите «Обзор» → «День» и раскройте три строки «Качество данных».

## HISTORY-28

[Проверка](../docs/research/history-comparison-results.md) · синтетический срез без сети. Из корня с Playwright и Edge, при доступном Node.js и Python 3.14 выполните `node prototype/tests/history-open-browser.cjs --preview`. Файл `private/order-demo/TradeScope-Open.html` остаётся вне Git. На странице «Обзор» выберите «День» и сравните «Проводки» и «Вклад». Группы создаются через «Имена и группы».

## HISTORY-27

[Проверка](../docs/research/history-contribution-results.md) · синтетический срез без сети. Из корня с Playwright и Edge, при доступном Node.js и Python 3.14 выполните `node prototype/tests/history-open-browser.cjs --preview`. Файл `private/order-demo/TradeScope-Open.html` остаётся вне Git. В «Обзоре» выберите «День», раскройте вклад и сравните #103 и #302.

## HISTORY-26

[Проверка](../docs/research/history-open-risk-results.md) · синтетический срез без сети. Из корня с Playwright и Edge, при доступном Node.js и Python 3.14 выполните `node prototype/tests/history-open-browser.cjs --preview`. Файл `private/order-demo/TradeScope-Open.html` остаётся вне Git. В «Обзоре» раскройте состав открытых позиций и выберите #305 для сверки.

## HISTORY-25

[Проверка](../docs/research/history-episode-results.md) · синтетический срез без сети. Из корня с Playwright и Edge, при доступном Node.js и Python 3.14 выполните `node prototype/tests/history-open-browser.cjs --preview`. Файл `private/order-demo/TradeScope-Open.html` остаётся вне Git. В «Сверке» раскройте Equity без ввода и вывода и выберите минимум.

## HISTORY-24

[Проверка](../docs/research/history-drawdown-results.md) · синтетический срез без сети. Из корня с Playwright и Edge, при доступном Node.js и Python 3.14 выполните `node prototype/tests/history-open-browser.cjs --preview`. Файл `private/order-demo/TradeScope-Open.html` остаётся вне Git. В разделе «Сверка» сравните исходную просадку и просадку без ввода и вывода в отдельном примере LAB-DD.

## HISTORY-23

[Проверка](../docs/research/history-period-check-results.md) · синтетический срез без сети. Из корня с Playwright и Edge, при доступном Node.js и Python 3.14 выполните `node prototype/tests/history-open-browser.cjs --preview`. Файл `private/order-demo/TradeScope-Open.html` остаётся вне Git. В обзоре выберите день и раскройте сверку счёта.

## HISTORY-22

[Проверка](../docs/research/history-floating-results.md) · синтетический срез без сети. Из корня с Playwright и Edge, при доступном Node.js и Python 3.14 выполните `node prototype/tests/history-open-browser.cjs --preview`. Файл `private/order-demo/TradeScope-Open.html` остаётся вне Git. Выберите «Обзор» → «День» → LAB-BUY.

## HISTORY-21

[Проверка](../docs/research/history-reconcile-results.md) · синтетический срез без сети. Из корня с Playwright и Edge, при доступном Node.js и Python 3.14 выполните `node prototype/tests/history-open-browser.cjs --preview`. Файл `private/order-demo/TradeScope-Open.html` остаётся вне Git. Сопоставьте #302 и #305.

## HISTORY-20

[Проверка](../docs/research/history-open-results.md) · синтетический срез без сети. Из корня с Playwright и Edge, при доступном Node.js и Python 3.14 выполните `node prototype/tests/history-open-browser.cjs --preview`. Файл `private/order-demo/TradeScope-Open.html` остаётся вне Git. Проверьте #301 и #304 на границе среза.

## HISTORY-19

[Риск прибыльных позиций](../docs/research/history-winners-results.md). Из корня выполнить `python -m unittest discover -s experiments/python -p test_history_money.py` и `node prototype/tests/history-money-browser.cjs --preview`. Нужны Python, Node.js, Playwright и Edge. Автономный пример `private/order-demo/TradeScope-Money.html` и четыре изображения содержат только синтетику. Без флага HTML остаётся в памяти.

## HISTORY-18

[Время в убытке и удержание прибыли](../docs/research/history-capture-results.md). Из корня выполнить `python -m unittest discover -s experiments/python -p test_history_money.py` и `node prototype/tests/history-money-browser.cjs --preview`. Нужны Python, Node.js, Playwright и Edge. Автономный пример `private/order-demo/TradeScope-Money.html` и четыре изображения содержат только синтетику. Без флага HTML остаётся в памяти.

## HISTORY-17

[Денежный путь закрытой позиции](../docs/research/history-money-results.md). Из корня выполнить `python -m unittest discover -s experiments/python -p test_history_money.py` и `node prototype/tests/history-money-browser.cjs --preview`. Нужны Python, Node.js, Playwright и Edge. Автономный пример `private/order-demo/TradeScope-Money.html` и четыре изображения содержат только синтетику. Без флага HTML остаётся в памяти.

## HISTORY-16

[Распределение MAE/MFE](../docs/research/history-ranges-results.md). Из корня выполнить `python -m unittest discover -s experiments/python -p test_history_excursions.py`, `node --test prototype/tests/history-excursions.test.cjs` и `node prototype/tests/history-ranges-browser.cjs --preview`. Нужны Python, Node.js, Playwright и Edge. В `private/order-demo/` создаются автономный `TradeScope-Ranges.html` и два изображения. Без флага проверка идёт в памяти. Используется только синтетика.

## HISTORY-15

[MAE/MFE закрытых позиций](../docs/research/history-excursions-results.md). Из корня запустить `python -m unittest discover -s experiments/python -p test_history_excursions.py` и `node prototype/tests/history-excursions-browser.cjs --preview`. Нужны Python, Node.js, Playwright и Edge. В `private/order-demo/` создаются автономный `TradeScope-Excursions.html` и два снимка экрана. Без флага проверка идёт в памяти. Все данные синтетические.

## HISTORY-14

[Входы и выходы в обзоре исполнения](../docs/research/history-legs-results.md). Запустить `node prototype/tests/history-overview-browser.cjs --preview`. В дополнение к HISTORY-13 создаются `private/order-demo/TradeScope-Coverage.html` и мобильный снимок второго примера. Нужны Python, Edge и Playwright. Только синтетика.

## HISTORY-13

[Исполнение в ежедневном обзоре](../docs/research/history-overview-results.md). Запустить `node prototype/tests/history-overview-browser.cjs --preview`. Требуются Python, Playwright и Edge. Сценарий сохраняет синтетический `private/order-demo/TradeScope-Overview.html` и два снимка экрана. Без флага HTML остаётся в памяти.

## HISTORY-12

[Цена первой сделки по окнам](../docs/research/history-prices-results.md). Из корня выполнить `python -m unittest discover -s experiments/python -p test_history_prices.py` и `node prototype/tests/history-prices-browser.cjs --preview`. Playwright и Edge сохранят синтетический `private/order-demo/TradeScope-ExecutionQuality.html` и два снимка экрана. Без флага HTML остаётся в памяти.

## HISTORY-11

[Задержка и спред](../docs/research/history-spreads-results.md). Из корня проекта выполнить `python -m unittest discover -s experiments/python -p test_history_spreads.py` и `node prototype/tests/history-spreads-browser.cjs --preview`. Нужны Playwright и Edge. Создаются `private/order-demo/TradeScope-Spreads.html` и два снимка экрана на синтетике. Без `--preview` проверка проходит в памяти.

## HISTORY-10

[Котировки и исполнения](../docs/research/history-quotes-results.md). Из корня проекта выполнить `python -m unittest discover -s experiments/python -p test_history_quotes.py` и `node prototype/tests/history-quotes-browser.cjs --preview`. Нужны Playwright и Edge. Сценарий сохраняет автономный пример `private/order-demo/TradeScope-Quotes.html` и два изображения. Без ключа `--preview` проверка идёт в памяти. Все данные синтетические.

## HISTORY-09

[Фиксированные серии](../docs/research/history-shift-results.md). Из корня проекта выполнить `python -m unittest discover -s experiments/python -p test_history_shift.py` и `node prototype/tests/history-shift-browser.cjs --preview`. Нужны Playwright и Edge. Сценарий формирует автономный `private/order-demo/TradeScope-Shift.html` из синтетических ордеров. Без ключа `--preview` проверка идёт в памяти. Подключение к MT5 не используется.

## HISTORY-08

[Сводка исполнения](../docs/research/history-distribution-results.md). Из корня проекта запустите `node --test prototype/tests/history-orders.test.cjs` и `node prototype/tests/history-orders-browser.cjs --preview`. Нужны Python, Node.js, Playwright и Edge. Сценарий собирает из синтетики `private/order-demo/TradeScope-Execution.html` и снимки интерфейса. MT5 и приватная выгрузка не нужны.

## HISTORY-07

[Условия проверки и ограничения](../docs/research/history-order-results.md). Автономные проверки из корня проекта без терминала — `python -m unittest discover -s experiments/python -p test_order_timing.py` и `node prototype/tests/order-timing-browser.cjs --preview` при доступных Playwright и Edge. Второй сценарий создаёт отдельную учебную страницу в `private/order-demo/`.

Будущий снимок v2 с ордерами сохраняется отдельно в `private/tickmill/history-v2.json`. Для сборки HTML по уже имеющемуся v2 выполнить `python experiments/python/tickmill_dashboard.py --orders`. Запись идёт в `private/tickmill/TradeScope-Tickmill-v2.html`. Вариант без аргументов оставлен для v1. Данные и настройки двух снимков не объединяются.

## HISTORY-01

[Условия и результат](../docs/research/tickmill-history-results.md). Только по явному поручению для отдельного инвесторского Tickmill-Demo в выделенной portable-копии H. Для получения снимка использован `experiments/python/tickmill_capture.py` с единственным аргументом, путём к закрытой копии H. Проверить профиль, сервер и отключённую автоторговлю до запуска. Ввести инвесторский пароль скрыто. Программа отключается от API, запущенную для чтения копию H после этого закрыть. С HISTORY-07 сборщик записывает только отдельный v2 и при повторном сборе заменяет прежнюю версию v2. Исходный v1 остаётся доступен.

Для обычной пересборки из уже полученного снимка достаточно `python experiments/python/tickmill_dashboard.py`. MT5 не запускается. Приватные файлы в `private/tickmill/` не публиковать. Проверки без персональных данных — `python -m unittest discover -s experiments/python -p test_tickmill_dashboard.py -v`.

## OVERVIEW-01

В корне проекта выполнить `python experiments/python/overview_case.py` и `python -m unittest discover -s experiments/python -p test_overview_lab.py -v`. Учебный пример выводит сводку и операции одного среза в JSON. Временная база удаляется после завершения. [Контрольные суммы в USD и ограничения](../docs/research/overview-results.md).

## WARM-22

Выделенная portable B, инвестор MetaQuotes-Demo, автоторговля выключена, защита [BENCH-01](#bench-01). Только при закрытой B. Скомпилировать RepairWarm.mq5 с соседними файлами. Переменные $lab и $control задать по [WARM-14](#warm-14), $run20 указывает на сохранённый каталог [WARM-20](#warm-20). В этой сборке подавляются все штатные первичные уведомления и намеренно прерывается основной советник. Не переносить в другой терминал или на VPS.

```powershell
python -m unittest discover -s experiments/python -p test_repair_report.py -v
$start = Get-Date
.\experiments\run-recover-warm.ps1 -LabRoot $lab -Repair -Scenarios 0
$runs = @(Get-ChildItem private -Directory -Filter 'Warm20*' |
    Where-Object { $_.CreationTime -ge $start -and (Test-Path -LiteralPath (Join-Path $_.FullName 'attempt_0.tsv')) })
if ($runs.Count -ne 1) { throw 'Expected one repair run' }
python experiments/python/repair_report.py $control $run20 $runs[0].FullName
```

Сохранённые данные можно сравнить офлайн последней командой. Отдельно проверить журнал терминала, состав графиков и хеш программы по схеме WARM-18. [Замеры и ограничения](../docs/research/repair-warm-results.md).

## WARM-21

Офлайн. Для первой команды достаточно синтетических примеров. Для второй нужны каталог архивного эталона $control и сохранённый каталог $run20 из [WARM-20](#warm-20). Не запускать терминал. Не удалять уведомления из исходного каталога. Потери воспроизводятся в памяти, журналы модели создаются во временных каталогах.

```powershell
python -m unittest discover -s experiments/python -p test_notice_recovery.py -v
python experiments/python/notice_report.py $control $run20
```

Во всех четырёх сценариях ожидаются 49 записей, 12 входов, 10 готовых инструментов и одинаковая последняя контрольная сумма модели. [Результаты и ограничения](../docs/research/notice-recovery-results.md).

## WARM-20

Только закрытая выделенная portable B, инвестор MetaQuotes-Demo, автоторговля выключена, защита [BENCH-01](#bench-01). Скомпилировать EntryWarm.mq5 с соседними файлами. Переменные $lab и $control задаются как в [WARM-14](#warm-14), $previous указывает на сохранённый каталог [WARM-19](#warm-19). Сценарий с преднамеренной остановкой основного советника и ложным сигналом роли 8 не переносить в другие терминалы или на VPS.

```powershell
python -m unittest discover -s experiments/python -p test_entry_report.py -v
$start = Get-Date
.\experiments\run-recover-warm.ps1 -LabRoot $lab -Entry -Scenarios 0
$runs = @(Get-ChildItem private -Directory -Filter 'Warm20*' |
    Where-Object { $_.CreationTime -ge $start -and (Test-Path -LiteralPath (Join-Path $_.FullName 'refused_8.txt')) })
if ($runs.Count -ne 1) { throw 'Expected one entry run' }
python experiments/python/entry_report.py $control $previous $runs[0].FullName
```

Сохранённые прогоны сравниваются офлайн последней командой. Отдельно проверить журнал терминала, состав графиков и хеш программы по схеме WARM-18. [Замеры и ограничения](../docs/research/entry-warm-results.md).

## WARM-19

Только закрытая выделенная portable B, инвестор MetaQuotes-Demo, автоторговля выключена, защита [BENCH-01](#bench-01). Скомпилировать TailWarm.mq5 с соседними файлами. Переменные $lab и $control задаются как в [WARM-14](#warm-14), $previous указывает на сохранённый каталог [WARM-18](#warm-18). Ветку с заданной аварией основного советника не переносить в другие терминалы или на VPS.

```powershell
python -m unittest discover -s experiments/python -p test_tail_report.py -v
$start = Get-Date
.\experiments\run-recover-warm.ps1 -LabRoot $lab -Tail -Scenarios 0
$runs = @(Get-ChildItem private -Directory -Filter 'Warm20*' |
    Where-Object { $_.CreationTime -ge $start -and (Test-Path -LiteralPath (Join-Path $_.FullName 'audited.txt')) })
if ($runs.Count -ne 1) { throw 'Expected one timed journal run' }
python experiments/python/tail_report.py $control $previous $runs[0].FullName
```

Сохранённые прогоны сравниваются офлайн последней командой с соответствующими путями. Отдельно проверить журнал терминала, состав графиков и хеш программы по схеме WARM-18. [Замеры и ограничения](../docs/research/tail-warm-results.md).

## WARM-18

Только выделенная закрытая portable B под инвестором MetaQuotes-Demo, автоторговля выключена, защита [BENCH-01](#bench-01). Скомпилировать JournalWarm.mq5 с соседними файлами. Переменные $lab и $control задаются как в [WARM-14](#warm-14). Сценарий намеренно прерывает основной тестовый советник после первого вердикта. Не переносить сборку в другие профили или на VPS.

```powershell
python -m unittest discover -s experiments/python -p test_journal_report.py -v
$start = Get-Date
.\experiments\run-recover-warm.ps1 -LabRoot $lab -Journal -Scenarios 0
$runs = @(Get-ChildItem private -Directory -Filter 'Warm20*' |
    Where-Object { $_.CreationTime -ge $start -and (Test-Path -LiteralPath (Join-Path $_.FullName 'grants.sqlite')) })
if ($runs.Count -ne 1) { throw 'Expected one journal run' }
python experiments/python/journal_report.py $control $runs[0].FullName
```

Для повторной проверки сохранённой серии достаточно последней команды с путём к её каталогу. Отдельно сверить имя программы и 12 загрузок в журнале терминала, заданное прерывание в GrantBook.mqh и совпадение хеша архивной сборки с isolation.json. [Разбор результатов](../docs/research/journal-warm-results.md).

## WARM-17

Офлайн-проверка журнала обоих мест очереди D. Запускать из корня проекта. Для второго шага переменные $control и $prefetch задают пути к LOAD-03 и [WARM-15](#warm-15). Тесты на синтетических данных выполняются без архивов.

```powershell
python -m unittest discover -s experiments/python -p test_grant_journal.py -v
python experiments/python/grant_report.py $control $prefetch
```

Программа воспроизводит назначения по порядку и на каждой границе проверяет отдельную копию временных баз до чтения следующего события. Прерывания касаются только специально созданных дочерних процессов Python. [Результаты и ограничения](../docs/research/grant-journal-results.md).

## WARM-16

Офлайн-восстановление после записи вердикта. Требуется Python, для сверки архивов задать пути $control к LOAD-03, $prefetch к [WARM-15](#warm-15), $mutations и $stale к [WARM-13](#warm-13) в сценариях 1 и 2. Синтетические проверки работают отдельно без архивов. Запускать из корня проекта.

```powershell
python -m unittest discover -s experiments/python -p test_verdict_recovery.py -v
python experiments/python/verdict_report.py $control $prefetch $mutations $stale
```

Исходные файлы используются только для чтения. Для каждого варианта создаётся временная база. В тесте прерывания завершаются только специально созданные дочерние процессы Python. [Результаты и границы моделирования](../docs/research/verdict-recovery-results.md).

## WARM-15

Только закрытая инвесторская демо-копия B по [BENCH-01](#bench-01). Компилировать PrefetchWarm.mq5 с соседними файлами. Переменные $lab и $control задаются как в [WARM-14](#warm-14). В $previous указать сохранённый каталог с измерениями WARM-14. Сравнение возможно полностью офлайн по двум уже имеющимся сериям.

```powershell
python -m unittest discover -s experiments/python -p test_prefetch_report.py -v
$start = Get-Date
.\experiments\run-recover-warm.ps1 -LabRoot $lab -Prefetch -Scenarios 3
$runs = @(Get-ChildItem private -Directory -Filter 'Warm20*' |
    Where-Object { $_.CreationTime -ge $start -and (Test-Path -LiteralPath (Join-Path $_.FullName 'refused_2.txt')) })
if ($runs.Count -ne 1) { throw 'Expected one prefetch run' }
python experiments/python/prefetch_report.py $control $previous $runs[0].FullName
```

Сценарий 3 включает две контролируемые подмены меток первого назначения и переход в новое поколение. Измеряются последующие десять решений. Для повторного анализа достаточно последней команды с путями к сохранённым сериям. В журнале сверить состав графиков и имя программы с isolation.json. [Разбор результатов и ограничения](../docs/research/prefetch-results.md).

## WARM-14

Только закрытая инвесторская демо-копия B по [BENCH-01](#bench-01). Компилировать CostWarm.mq5 с соседними файлами. Переменные $lab и $control — пути к B и эталону LOAD-03, как в WARM-10. Замер 0 использует разделённую проверку и фиксированный архив. [Результаты](../docs/research/queue-cost-results.md).

```powershell
python -m unittest discover -s experiments/python -p test_cost_report.py -v
$start = Get-Date
.\experiments\run-recover-warm.ps1 -LabRoot $lab -Cost -Scenarios 0
$runs = @(Get-ChildItem private -Directory -Filter 'Warm20*' |
    Where-Object { $_.CreationTime -ge $start -and (Test-Path -LiteralPath (Join-Path $_.FullName 'isolation.json')) })
if ($runs.Count -ne 1) { throw 'Expected one protected measurement' }
python experiments/python/cost_report.py $control $runs[0].FullName
```

Повторная сверка без терминала требует только последней команды с путём к ранее сохранённой серии. Проверить совпадение имени программы из isolation.json с записями загрузки и снятия в журнале. При ошибке сверки остановиться до разбора. Измерение относится к обработке решений диспетчера.

## BENCH-01

Для run-recover-warm.ps1 и run-tick-probe.ps1 используется общий bench-profile.ps1. Только Windows с PowerShell 7.2 или новее, закрытая выделенная portable B, инвестор MetaQuotes-Demo, автоторговля выключена. Старые скрипты не получают эту защиту автоматически. [Результаты и ограничения](../docs/research/bench-profile-results.md).

Офлайн-проверка из корня проекта без запуска MT5. Для второй части переменная $lab должна указывать на выделенную B. Пока выполняется опись, не открывать терминал или редактор на стенде.

```powershell
python -m unittest discover -s experiments/python -p test_bench_profile.py -v
. .\experiments\bench-profile.ps1
$guard = Enter-BenchGuard $lab
try {
    $guard | Select-Object Profiles,Charts,Bindings,Experts
} finally {
    foreach ($handle in $guard.Handles) { $handle.Dispose() }
}
```

Скрипты сами включают защиту до запуска. При несовпадении профиля или занятых файлах проверить причину. Не запускать вручную с отключёнными проверками. Новая копия EX5 имеет уникальное имя и сохраняется с созданным профилем в TradeScopeChartArchive. Первый запуск для очереди D и сверка прежних файлов описаны в [WARM-14](#warm-14).

## WARM-13

Условия и пути как в WARM-12. Компилировать SplitWarm.mq5 с соседними файлами, включая SplitGate.mqh. Сначала выполнить проверку [BENCH-01](#bench-01). Не запускать повторно ради уже полученных замеров. Скрипт отказывается начинать при 99 каталогах и сохраняет свои профили в TradeScopeChartArchive внутри B после закрытия.

```powershell
python -m unittest discover -s experiments/python -p test_split_timing.py
$start = Get-Date
.\experiments\run-recover-warm.ps1 -LabRoot $lab -Split -Scenarios 3,4,0,1,2
$runs = @(Get-ChildItem private -Directory -Filter 'Warm20*' |
    Where-Object { $_.CreationTime -ge $start -and (Test-Path -LiteralPath (Join-Path $_.FullName 'finish.txt')) } |
    Sort-Object Name | Select-Object -ExpandProperty FullName)
python experiments/python/integrity_report.py --split $control @runs
```

Сценарии 0–2 повторяют входы WARM-12 с разделённой блокировкой. В 3 другой график меняет поколение, пока файл открыт. Контроль 4 удерживает общую блокировку непрерывно. Для сравнения использовать hold_median_us и total_locked_median_us. Поле median_us в этом режиме измеряет участок от начала окончательной проверки до закрытия файла.

## WARM-12

[Результаты](../docs/research/integrity-results.md) · [IntegrityWarm](mql5/IntegrityWarm.mq5) · [проверка в диспетчере](mql5/IntegrityGate.mqh) · [сверка](python/integrity_report.py)

Только для изолированной закрытой демо-копии B под инвестором с выключенной автоторговлей и профилем TradeScopeWarmup. Задать в PowerShell 7 переменные $lab и $control, как в WARM-10. Скомпилировать IntegrityWarm.mq5 рядом с RecoverWarm.mq5, RecordDigest.mqh и IntegrityGate.mqh. Включить ключ Integrity. Отдельная сборка запускает десять читателей и один диспетчер без аварийных сценариев.

```powershell
python -m unittest discover -s experiments/python -p test_integrity_report.py
$start = Get-Date
.\experiments\run-recover-warm.ps1 -LabRoot $lab -Integrity -Scenarios 0,1,2
$runs = @(Get-ChildItem private -Directory -Filter 'Warm20*' |
    Where-Object { $_.CreationTime -ge $start -and (Test-Path -LiteralPath (Join-Path $_.FullName 'offer_1_0_0.txt')) } |
    Sort-Object Name | Select-Object -ExpandProperty FullName)
python experiments/python/integrity_report.py $control @runs
```

Контрольный набор привязан к сохранённому LOAD-03. При смене истории или представления чисел сначала разобрать расхождения. Не обновлять хеш по файлу кандидата. Сценарий 0 ожидает полный приём, 1 — восемь отказов с последующим успешным повтором, 2 — две разные причины отказа EURUSD и неполный итог. Значение ready у запуска относится к готовности программы к старту. Итог инструмента проверять по verified или rejected в нужном поколении.

## WARM-11

[Результаты](../docs/research/cascade-results.md) · [CascadeWarm](mql5/CascadeWarm.mq5) · [журнал смены диспетчера](mql5/CascadeCoordinator.mqh) · [проверка](python/cascade_report.py)

Только отдельная закрытая portable-копия B по условиям WARM-10 ниже. **Основной диспетчер и первый резерв намеренно завершаются с критической ошибкой MQL5.** Не использовать на рабочих профилях или VPS. Скомпилировать CascadeWarm.mq5 в MetaEditor с соседними RecoverWarm.mq5, CascadeCoordinator.mqh и RecordDigest.mqh. Целевая сборка выбирается ключом Cascade. На 13 графиках работают 10 читателей и 3 программы управления. Данные и журнал SQLite остаются локально.

Сценарии 0 и 1 прерывают транзакцию после первой и второй вставки. Сценарий 2 прерывает работу после фиксации, 5 и 6 — после первого и второго файловых обновлений. Сценарий 3 оставляет неподтверждённое чтение EURUSD. Сценарий 4 повреждает запись очереди, ожидается остановка выдачи. Для запуска указать в PowerShell 7 пути к B и каталогу эталона ScaleActive из LOAD-03.

```powershell
python -m unittest discover -s experiments/python -p test_cascade_report.py
$start = Get-Date
.\experiments\run-recover-warm.ps1 -LabRoot $lab -Cascade -Scenarios 5,6,0,1,2,3,4
$runs = @(Get-ChildItem private -Directory -Filter 'Warm20*' |
    Where-Object { $_.CreationTime -ge $start -and (Test-Path -LiteralPath (Join-Path $_.FullName 'worker_12.tsv')) } |
    Sort-Object Name | Select-Object -ExpandProperty FullName)
python experiments/python/cascade_report.py $control @runs
```

Для каждого прогона подтвердить в журнале выделенной B две записи аварийного завершения CascadeWarm. Сверить момент сбоя с наблюдениями ролей 10 и 11. Само наличие файла finish не означает успеха. Для сценария 4 проверяется именно статус blocked.

## WARM-10

[Результаты](../docs/research/dispatcher-recovery-results.md) · [RecoverWarm](mql5/RecoverWarm.mq5) · [сценарий](run-recover-warm.ps1) · [сверка](python/recover_report.py)

Только для закрытой выделенной portable-копии B с MetaQuotes-Demo, инвесторским доступом, выключенной автоторговлей и шаблоном TradeScopeWarmup. **В сценариях 1–3 основной диспетчер намеренно завершается с критической ошибкой MQL5.** Не устанавливать в рабочие профили. Не переносить на VPS. Компилировать в MetaEditor рядом с RecordDigest.mqh. Десять читателей используют отдельные графики, ещё два нужны диспетчерам.

В PowerShell 7 из корня проекта задать `$lab` путём к B, `$control` каталогом контрольной серии ScaleActive из LOAD-03. Вариант 0 — штатное снятие, 1 — авария, 2 — авария с повреждённой описью, 3 — задержка захвата. Запускать по очереди. Закрытие выполняется для созданной процессом тестовой копии. При ошибке сверить состояние B и новых файлов перед повтором.

```powershell
python -m unittest discover -s experiments/python -p test_recover_report.py
$start = Get-Date
.\experiments\run-recover-warm.ps1 -LabRoot $lab -Scenarios 0,1,2,3
$runs = @(Get-ChildItem private -Directory -Filter 'Warm20*' |
    Where-Object { $_.CreationTime -ge $start -and (Test-Path -LiteralPath (Join-Path $_.FullName 'worker_11.tsv')) -and !(Test-Path -LiteralPath (Join-Path $_.FullName 'worker_12.tsv')) } |
    Sort-Object Name | Select-Object -ExpandProperty FullName)
python experiments/python/recover_report.py $control @runs
```

Для аварийных прогонов отдельно сверить запись о критическом завершении RecoverWarm с журналом MQL5 этой копии за нужное время. Результаты архивного чтения и журналы в Git не добавлять. В сценарии 2 ожидается отказ в допуске всех читателей.

## BURST-10

Из корня проекта выполнить

```powershell
python experiments/python/burst_shared_report.py
python -m unittest discover -s experiments/python -p test_burst_shared.py -v
```

[Сценарий](python/burst_shared_report.py) сравнивает две схемы хранения отказов в пяти парах тестовых баз. В выводе `pool` обозначает число разных блоков, `shared` — использование одного списка контрольных сумм на точные повторы. Размеры в байтах, время в миллисекундах. Синтетика, только временные базы и собственные дочерние процессы. [Результаты](../docs/research/burst-shared-results.md).

## BURST-09

Из корня проекта выполнить

```powershell
python experiments/python/burst_growth.py
python -m unittest discover -s experiments/python -p test_burst_growth.py -v
```

[Измеритель](python/burst_growth.py) сравнивает разные и повторяющиеся отказы в двух парах временных баз, по 21 измерению после прогрева. Размеры указаны в байтах, время открытия в миллисекундах. Синтетика, без терминала и сети. [Метод и результаты](../docs/research/burst-growth-results.md).

## BURST-08

Из корня проекта выполнить

```powershell
python experiments/python/burst_gaps_report.py
python -m unittest discover -s experiments/python -p test_burst_gaps.py -v
```

[Сценарий](python/burst_gaps_report.py) сравнивает полный, частичный и отсутствующий повтор после отказа очереди и серию из 16 отказов. Объёмы файлов указаны в байтах. Синтетика и временные базы, без терминала и сети. Тест аварии завершает только собственные дочерние процессы. [Результаты](../docs/research/burst-gaps-results.md).

## BURST-07

Из корня проекта выполнить

```powershell
python experiments/python/burst_compact_report.py
python -m unittest discover -s experiments/python -p test_burst_compact.py -v
```

[Сценарий](python/burst_compact_report.py) сравнивает контроль, очистку и очистку после одного отказа записи. Размеры файлов в байтах. Тест аварии завершает только собственные дочерние процессы на временных базах. Данные синтетические, терминал и сеть не нужны. [Результаты](../docs/research/burst-compact-results.md).

## BURST-06

Из корня проекта выполнить

```powershell
python experiments/python/burst_index_report.py
python -m unittest discover -s experiments/python -p test_burst_index.py -v
```

[Сценарий](python/burst_index_report.py) сравнивает два временных файла SQLite для каждого из четырёх вариантов фильтрации при одинаковой синтетической нагрузке. В выводе `limit=0` отключает фильтр, `null` означает полный индекс, остальные значения ограничивают число записей. Размеры указаны в байтах. Терминал и сеть не нужны. [Результаты](../docs/research/burst-index-results.md).

## BURST-05

Локальные синтетические данные и временные базы SQLite. Используются пакеты смешанной серии [BURST-04](#burst-04). Потеря подтверждения моделируется повторным открытием баз без сохранения ответа отправителем.

```powershell
python -m unittest discover -s experiments/python -p test_burst_dedup.py -v
python experiments/python/burst_dedup_report.py
```

Отдельно проверяются отказ приёма оригинала, конфликт содержимого и повтор неизменного пакета. [Наблюдения и ограничения](../docs/research/burst-dedup-results.md).

## BURST-04

Офлайн. Используются временные базы и синтетические данные [BURST-03](#burst-03). Из 24 запусков в 12 аварийно завершается только специально созданный процесс отправителя. Терминал, сеть и учётная запись не используются.

```powershell
python -m unittest discover -s experiments/python -p test_burst_chunks.py -v
python experiments/python/burst_chunks.py
```

Сравниваются 128 КиБ полезных данных порциями по 64, 16 и 4 КиБ. В JSON held равен D для вспомогательного пакета и T для торгового. Идентификаторы в overflow_ids и overflow_sl_ids представлены включительными диапазонами. detail_replies содержит число байтов сформированных ответов на детали. [Результаты и ограничения](../docs/research/burst-chunk-results.md).

## BURST-03

Офлайн. Только синтетика и две временные базы SQLite на запуск. Пока дочерний процесс ждёт подтверждения, создавший его процесс пишет новые события и доставляет сообщения о состоянии. В половине запусков дочерний процесс аварийно завершается после записи у приёмника. Терминал, сеть и учётная запись не используются.

```powershell
python -m unittest discover -s experiments/python -p test_burst_parallel.py -v
python experiments/python/burst_parallel.py
```

Ожидаются 16 запусков. В каждой паре со штатным ответом и его потерей должны совпасть состав потерь и финансовый итог. Для held значение T означает пакет торговых событий, D — вспомогательные детали. [Результаты и ограничения](../docs/research/burst-parallel-results.md).

## BURST-02

Офлайн, только синтетические записи и временные базы SQLite. Первая команда проверяет границы восстановления, вторая выполняет 17 наборов с тремя отдельными точками отказа. В каждом запуске принудительно завершается только специально созданный дочерний процесс стенда. Для опыта не нужны терминал, сеть или учётная запись.

```powershell
python -m unittest discover -s experiments/python -p test_burst_restart.py -v
python experiments/python/burst_restart.py
```

Ожидаются 51 запуск, одинаковый остаток во всех трёх точках каждого набора и совпадение номеров пробелов с [BURST-01](../docs/research/burst-results.md). [Результаты и ограничения](../docs/research/burst-restart-results.md).

## LAT-08

Синтетические исправления истории задержек. Для каждого снимка выводятся условная минута, число пригодных ордеров по окнам, разность медиан в мс и изменения предупреждений. Для изменения указаны вид предупреждения, индекс окна, действие, минута первой публикации и причина.

```powershell
python experiments/python/shift_revisions_report.py
python -m unittest discover -s experiments/python -p test_shift_revisions.py -v
```

[Результаты и ограничения](../docs/research/shift-revisions-results.md).

## LAT-07

Проверка действующего стоп-уровня и восстановления спорной истории. Только синтетика. В каждой строке отчёта приведены статус, интервал в мс и признак перескока.

```powershell
python experiments/python/stop_versions_report.py
python -m unittest discover -s experiments/python -p test_stop_versions.py -v
```

[Результаты и ограничения](../docs/research/stop-versions-results.md).

## LAT-06

Из корня проекта выполнить

```powershell
python experiments/python/clock_process_report.py
python -m unittest discover -s experiments/python -p test_clock_process.py -v
```

[Сценарий](python/clock_process_report.py) запускает два собственных дочерних процесса и использует локальные каналы. B штатно перезапускается между фазами одного из контрольных блоков. Терминал, архивы и сеть не нужны. Времена в мкс, тройки чисел — минимум, медиана и максимум. [Результаты и ограничения](../docs/research/clock-process-results.md).

## LAT-05

Из корня проекта выполнить

```powershell
python experiments/python/clock_pair_report.py
python -m unittest discover -s experiments/python -p test_clock_pair.py -v
```

[Сценарий](python/clock_pair_report.py) сравнивает время входа в обработчики A и B на синтетических данных. Вывод времени в микросекундах. Сетевые подключения, архивы и MT5 не нужны. [Результаты и ограничения](../docs/research/clock-pair-results.md).

## LAT-04

Из корня проекта выполнить

```powershell
python experiments/python/fill_latency_report.py
python -m unittest discover -s experiments/python -p test_fill_latency.py -v
```

[Сценарий](python/fill_latency_report.py) фиксирует интервалы H до раскрытия времён инициатора. Все данные синтетические. Терминал, архивы и сеть не нужны. [Результаты и ограничения](../docs/research/fill-latency-results.md).

## LAT-03

Из корня проекта выполнить

```powershell
python experiments/python/journal_latency_report.py
python -m unittest discover -s experiments/python -p test_journal_latency.py -v
```

[Сценарий](python/journal_latency_report.py) использует только синтетические записи и учебные интервалы. Длительности журнала J сопоставляются с запросами до раскрытия таймеров. Терминал, архивы и сеть не нужны. [Результаты и ограничения](../docs/research/journal-latency-results.md).

## TICKS-24

В корне проекта выполнить `python experiments/python/tick_quarantine_report.py` и `python -m unittest discover -s experiments/python -p test_tick_quarantine.py -v`. В двух сериях по десять синтетических инструментов изменяется средний снимок одного журнала в отдельной временной копии. Ожидаются восемь проверенных результатов до возврата соседа, девять после и одно исключение с причиной. Повтор после потери ответа совпадает по квитанции. MT5 и сеть не используются.

[Результаты и ограничения](../docs/research/tick-quarantine-results.md).

## TICKS-23

Из корня проекта запустить `python experiments/python/tick_takeover_report.py` и `python -m unittest discover -s experiments/python -p test_tick_takeover.py -v`. Четыре серии на временных SQLite завершают дочерний процесс диспетчера до и после фиксации передачи. Ожидается десять результатов в каждой серии после повторной проверки запоздалого журнала. Отдельный тест воспроизводит блокировку очереди при повреждении истории. Без сети и MT5.

[Результаты и ограничения](../docs/research/tick-takeover-results.md).

## TICKS-22

Из корня проекта запустить `python experiments/python/tick_handoff_report.py` и `python -m unittest discover -s experiments/python -p test_tick_handoff.py`. Стенд на временных SQLite последовательно останавливает собственные дочерние процессы на пяти границах передачи, по одной серии на каждое место. После фиксации ожидаются одна квитанция, одно оставшееся назначение и отсутствие готовых результатов до проверки журналов. Сеть и MT5 не используются.

[Результаты и ограничения](../docs/research/tick-handoff-results.md).

## TICKS-21

Два занятых места с незавершёнными пакетами тиков на временных SQLite. Два сценария по десять синтетических инструментов. В отчёте failed и reused_slot обозначают номер аварийно завершившегося участника и номер освободившегося места. Порядок допусков после выхода указан в admissions, длительность повторной проверки выхода и последующей работы через одно место в after_retirement_ms.

```powershell
python experiments/python/tick_dual_stall.py
python -m unittest discover -s experiments/python -p test_tick_dual_stall.py -v
```

[Результаты и ограничения](../docs/research/tick-dual-stall-results.md).

## TICKS-20

Управляемая пауза собственного дочернего процесса после первой записи. Временные файлы, десять синтетических журналов, два места. Сопоставляются возврат владельца и его аварийный выход с последующим восстановлением. В отчёте JSON held_ms означает длительность паузы до команды, peers_ms — время до завершения последнего соседа и after_exit_ms — время восстановления после подтверждённого аварийного выхода.

```powershell
python experiments/python/tick_stall.py
python -m unittest discover -s experiments/python -p test_tick_stall.py -v
```

[Результаты и ограничения](../docs/research/tick-stall-results.md).

## TICKS-19

Независимый процесс с абсолютным расписанием каждые 10 мс на фоне восстановления TICKS-18. Четыре серии с контрольным ожиданием и лимитами 2, 4 и 10. В отчёте JSON поле common соответствует первым 1,5 с, full — всем срокам до конца каждого прогона. Время в мс. Только временные синтетические данные.

```powershell
python experiments/python/tick_observer_lag.py
python -m unittest discover -s experiments/python -p test_tick_observer_lag.py -v
```

[Результаты и ограничения](../docs/research/tick-observer-lag-results.md).

## TICKS-18

Десять независимых синтетических журналов, лимиты 2 и 10, по три штатные серии и один отказ на лимит. Измерение текущего рабочего набора реализовано для Windows и Linux. Отчёт JSON содержит сводку и результаты каждого инструмента от общего старта. Время в мс, память в сводке в МиБ и в отдельных прогонах в байтах.

```powershell
python experiments/python/tick_fanout.py
python -m unittest discover -s experiments/python -p test_tick_fanout.py -v
```

[Результаты и ограничения](../docs/research/tick-fanout-results.md).

## TICKS-17

Сравнение TICKS-16 (deferred) с использованием единой проверенной последовательности страниц в каждой транзакции (shared). Запуски используют временные файлы и синтетические данные. Для сопоставления перезапусков из experiments/python выполнить `python -c "from tick_package_report import report; assert report(True) == report(shared=True)"`. Затем из корня проекта запустить проверки и замер. Время в мс, память в байтах.

```powershell
python -m unittest discover -s experiments/python -p test_tick_shared_pages.py -v
python experiments/python/tick_deferred_profile.py --shared-pages
```

[Результаты и ограничения](../docs/research/tick-shared-pages-results.md).

## TICKS-16

Парное сравнение исходного восстановления и режима с итоговым расчётом после записи пакета. Временные файлы, только синтетика. В отчёте recover обозначает исходный путь, deferred — экспериментальный. Время в мс, память в байтах. Сначала из experiments/python сопоставить результаты перезапусков командой `python -c "from tick_package_report import report; assert report() == report(True)"`. Затем из корня проекта выполнить проверки и измерения.

```powershell
python -m unittest discover -s experiments/python -p test_tick_deferred.py -v
python experiments/python/tick_deferred_profile.py
```

[Результаты и ограничения](../docs/research/tick-deferred-results.md).

## TICKS-15

Затраты на запись пакета, восстановление и повторное чтение. На синтетике сравниваются 1, 9 и 33 исходные версии по 512 тиков. Первый запуск выводит медианы и измерения каждой фазы в JSON. Время приведено в мс, память и файлы в байтах. Второй запуск отдельно считает запросы SQLite без замера скорости.

```powershell
python experiments/python/tick_package_profile.py
python experiments/python/tick_package_profile.py --trace
python -m unittest discover -s experiments/python -p test_tick_package_profile.py -v
```

[Результаты и ограничения](../docs/research/tick-package-profile-results.md).

## TICKS-14

Восстановление ожидаемого продолжения из временной базы без передачи котировок новому процессу. В отчёте приведены ответы после пяти остановок автора и три причины отказа при отсутствии или подмене сохранённого пакета. Используются только синтетические данные.

```powershell
python experiments/python/tick_package_report.py
python -m unittest discover -s experiments/python -p test_tick_package.py -v
```

[Результаты и ограничения](../docs/research/tick-package-results.md).

## TICKS-13

Предварительное подтверждение ожидаемой цепочки в отдельной временной базе. Пять аварийных остановок собственных тестовых процессов. В отчёте указаны число сохранённых снимков, состояние отметки и допуск учебных позиций при восстановлении. Только синтетика. Исходный пакет доступен родительскому процессу.

```powershell
python experiments/python/tick_intent_report.py
python -m unittest discover -s experiments/python -p test_tick_intent.py -v
```

[Результаты и ограничения](../docs/research/tick-intent-results.md).

## TICKS-12

Синтетические проверки остановки при записи подтверждения и задержки старого процесса. Только временные SQLite и дочерние процессы стенда. В отчёте recovery показывает результат перезапуска и запоздалых записей, rollback — допуск позиции до изменения, после остановки и после отката двух файлов.

```powershell
python experiments/python/tick_anchor_store_report.py
python -m unittest discover -s experiments/python -p test_tick_anchor_store.py -v
```

[Результаты и ограничения](../docs/research/tick-anchor-store-results.md).

## TICKS-11

Синтетический контроль совместного отката журнала тиков и контрольной отметки. Используются временные SQLite и подтверждение в памяти. В отчёте видны статус первого символа и позиции с полными MAE/MFE для каждого состояния.

```powershell
python experiments/python/tick_anchors_report.py
python -m unittest discover -s experiments/python -p test_tick_anchors.py -v
```

[Результаты и ограничения](../docs/research/tick-anchors-results.md).

## TICKS-10

Первая команда выполняет синтетические проверки. Для второй нужны те же локальные архивы, что и для [TICKS-06](#ticks-06). Позиции учебные. Отдельные тестовые процессы прерываются только на временных базах, терминал не нужен.

```powershell
python -m unittest discover -s experiments/python -p test_tick_version_metrics.py -v
python experiments/python/tick_version_metrics_report.py $control $run20 $run22
```

[Сценарий](python/tick_version_metrics_report.py) сравнивает допуск позиций по последней версии и с учётом всех сохранённых наблюдений. Средние даны в пунктах. [Результаты и ограничения](../docs/research/tick-version-metrics-results.md).

## TICKS-09

Первая команда выполняет синтетические проверки, включая остановку собственных дочерних процессов. Для второй нужны те же локальные архивы, что и для [TICKS-06](#ticks-06). Версии смоделированы изменением доступности существующих строк. Базы временные, терминал не нужен.

```powershell
python -m unittest discover -s experiments/python -p test_tick_versions.py -v
python experiments/python/tick_versions_report.py $control $run20 $run22
```

[Сценарий](python/tick_versions_report.py) сравнивает четыре случая смены версии при двух последовательных прерываниях. [Результаты и ограничения](../docs/research/tick-versions-results.md).

## TICKS-08

Первая команда выполняет синтетические проверки, включая остановку собственных дочерних процессов. Для второй нужны те же локальные архивы, что и для [TICKS-06](#ticks-06). Все рабочие базы временные. Терминал не нужен.

```powershell
python -m unittest discover -s experiments/python -p test_tick_witness.py -v
python experiments/python/tick_witness_report.py $control $run20 $run22
```

[Сценарий](python/tick_witness_report.py) восстанавливает прежний интервал из страниц и проверяет его по отдельно сохранённой отметке. [Результаты и ограничения](../docs/research/tick-witness-results.md).

## TICKS-07

Первая команда выполняет синтетические проверки. Для второй нужны те же локальные архивы, что и для [TICKS-06](#ticks-06). Позиции и советники учебные, базы временные, терминал не нужен.

```powershell
python -m unittest discover -s experiments/python -p test_tick_revision.py -v
python experiments/python/tick_revision_report.py $control $run20 $run22
```

[Сценарий](python/tick_revision_report.py) сверяет состав выборки MAE/MFE до и после двух изменений истории. Средние в пунктах считаются по каждому советнику и символу отдельно. [Результаты и ограничения](../docs/research/tick-revision-results.md).

## TICKS-06

Первая команда использует синтетические данные. Для второй нужны те же три локальных архива, что и для [TICKS-05](#ticks-05). Новые котировки моделируются исключением существующих строк из первого снимка. Тестовые процессы работают с временными базами. Терминал не нужен.

```powershell
python -m unittest discover -s experiments/python -p test_tick_late.py -v
python experiments/python/tick_late_report.py $control $run20 $run22
```

[Сценарий](python/tick_late_report.py) проверяет изменение истории внутри повторного чтения, за его пределами и оба изменения вместе. [Результаты и ограничения](../docs/research/tick-late-results.md).

## TICKS-05

Первая команда использует синтетические данные. Для второй нужны каталог Active из LOAD-03 и сохранённые каталоги [WARM-20](#warm-20) и [WARM-22](#warm-22). Исходные архивы читаются без правки. Тестовые процессы работают с временными базами, намеренно завершается только собственный дочерний процесс. Терминал не нужен.

```powershell
python -m unittest discover -s experiments/python -p test_tick_parallel.py -v
python experiments/python/tick_parallel_report.py $control $run20 $run22
```

[Сценарий](python/tick_parallel_report.py) проверяет десять журналов в контроле и трёх аварийных сериях. [Результаты и ограничения](../docs/research/tick-parallel-results.md).

## TICKS-04

Офлайн. Для первой команды достаточно синтетических примеров. Для второй нужны каталог архивного эталона $control и сохранённые каталоги $run20 и $run22 из [WARM-20](#warm-20) и [WARM-22](#warm-22). Позиции учебные. Журналы создаются во временных каталогах, терминал не нужен.

```powershell
python -m unittest discover -s experiments/python -p test_tick_excursions.py -v
python experiments/python/tick_excursion_report.py $control $run20 $run22
```

Контроль без потерь подтверждает 8/8 позиций. При каждом одиночном конфликте допустимы 6/8. У двух затронутых позиций поле full_after должно быть null. [Результаты и ограничения](../docs/research/tick-excursion-results.md).

## TICKS-03

Офлайн. Первая команда использует только синтетические данные. Для второй нужны каталог архивного эталона $control и сохранённые каталоги $run20 и $run22 из [WARM-20](#warm-20) и [WARM-22](#warm-22). Исходные данные читаются без правки. Сбои воспроизводятся только во временных базах. Терминал не нужен.

```powershell
python -m unittest discover -s experiments/python -p test_tick_recovery.py -v
python experiments/python/tick_recovery_report.py $control $run20 $run22
```

Контроль должен восстановить 20 потоков. После повреждения одной базы и в двух опытах с поздними тиками девять других журналов должны совпасть с контролем. [Результаты и ограничения](../docs/research/tick-recovery-results.md).

## TICKS-02

[Результаты](../docs/research/tick-journal-results.md) · [пассивный измеритель](mql5/TickProbe.mq5) · [состояние](mql5/TickJournal.mqh) · [запуск](run-tick-probe.ps1) · [сверка](python/tick_journal_report.py)

Только для выделенной закрытой portable-копии B с профилем TradeScopeWarmup, MetaQuotes-Demo Hedging USD, инвестор, автоторговля выключена. Скомпилировать TickProbe.mq5 рядом с TickJournal.mqh и RecordDigest.mqh. В PowerShell из корня проекта задать `$lab` путём к B. Сценарий создаёт отдельные профили и завершает только собственный процесс. Автоматической смены счёта или списка инструментов нет.

```powershell
python -m unittest discover -s experiments/python -p test_tick_journal_report.py
.\experiments\run-tick-probe.ps1 -LabRoot $lab -Trial Survey
.\experiments\run-tick-probe.ps1 -LabRoot $lab -Trial Fixture
.\experiments\run-tick-probe.ps1 -LabRoot $lab -Trial Archive -InterruptArchive
```

Survey проверяет продвижение котировок за 12 с. Fixture проверяет поздний тик, повторы и конфликт после планового перезапуска. Archive воспроизводит пятиминутный диапазон ускоренно. Ключ InterruptArchive дополнительно закрывает B в середине первого этапа и снова открывает ту же серию. Для живой серии выполнить `.\experiments\run-tick-probe.ps1 -LabRoot $lab -Trial Live`. Проверка свежести обоих инструментов встроена. Другую пару задают через Pair0 и Pair1 только из уже выбранных символов. Серию на других инструментах оценивать отдельно.

Идентификатор выводится при старте. Для завершённой серии присвоить его переменной `$session` и выполнить `python experiments/python/tick_journal_report.py (Join-Path private $session)`. Для продолжения прерванного Archive при закрытой B использовать `.\experiments\run-tick-probe.ps1 -LabRoot $lab -Trial Archive -ResumeSession $session`. Для Live требуется исходный режим и исходные имена инструментов. Продолжение использует исходное окно. Если за время простоя окно закончилось, отметить дозагрузку истории отдельно от живого измерения.

Не удалять исходные журналы и файлы состояния. Для повтора с начала запускать новую серию. При утерянной базе, несовпадении назначения или повреждённой цепочке результат остаётся неподтверждённым. Диагностика, локальные базы и паспорта остаются вне Git.

## Проверка документов и расчётов

[WARM-09](../docs/research/fence-restart-results.md) · Отказ диспетчера при двух занятых местах. `python -m unittest discover -s experiments/python -p test_fence_restart.py`.

[VPS-03](../docs/research/profile-gate-results.md) · Состав профиля и удаление наблюдателя. `python -m unittest discover -s experiments/python -p test_profile_gate.py`.

[PERF-01](../docs/research/load-gate-results.md) · Критерии нагрузки и редкие паузы. `python -m unittest discover -s experiments/python -p test_load_gate.py`.

[SHARE-01](../docs/research/share-results.md) · Что раскрывают два отчёта. `python -m unittest discover -s experiments/python -p test_share_lab.py`.

[MATCH-01](../docs/research/match-window-results.md) · Границы сопоставления с тестером. `python -m unittest discover -s experiments/python -p test_match_window.py`.

[STUDY-02](../docs/research/study-cut-results.md) · Историческая выборка без будущих правок. `python -m unittest discover -s experiments/python -p test_study_cut.py`.

[VER-02](../docs/research/role-results.md) · Роли советников и состав групп. `python -m unittest discover -s experiments/python -p test_role_lab.py`.

Из корня запустите `python experiments/python/document_checks.py`, затем `python -m unittest discover -s experiments/python`. [Сводка и ограничения CHECK-01](../docs/audits/readiness.md).

## WARM-08 · Два занятых места и повреждение очереди

[Условия и результаты](../docs/research/fence-warm-results.md). Для воспроизведения нужен PowerShell 7, закрытая portable B с профилем TradeScopeWarmup, инвесторским подключением MetaQuotes-Demo и выключенной автоторговлей. Скомпилировать [FenceWarm](mql5/FenceWarm.mq5) в MetaEditor рядом с исходником. Указать в $lab путь к B, в $control каталог исходного запуска LOAD-03 Active с тем же фиксированным архивом. Размеры рядов привязаны к этому эталону. Скрипт создаёт три отдельных профиля с 10 + 1 графиками и закрывает каждую копию после испытания.

```powershell
$before = Get-Date
.\experiments\run-fence-warm.ps1 -LabRoot $lab
$runs = @(Get-ChildItem private -Directory -Filter 'FenceWarm*' |
    Where-Object CreationTime -ge $before | Sort-Object Name | Select-Object -ExpandProperty FullName)
if ($runs.Count -ne 3) { throw 'Expected three runs' }
python experiments/python/fence_report.py $control @runs
```

Без терминала и частных файлов доступна синтетическая проверка `python -m unittest discover -s experiments/python -p test_fence_report.py`.

## QUEUE-01 · Нагрузка наблюдателя

[Результаты и условия](../docs/research/event-lag-results.md). Для нового опыта нужна закрытая отдельная portable-копия B из LAT-02 с теми же ограничениями и разрешённым WebRequest для http://127.0.0.1:8000. Скомпилировать [EventLag](mql5/EventLag.mq5) в MetaEditor, указать $lab путём к B. Встроенный локальный приёмник занимает порт только на время пары запусков и вызывает run-event-lag.ps1. Каждая пара меняет роли графиков. По умолчанию сигнал состояния идёт через временную переменную терминала. Для контроля с обратными событиями использовать --chart-pulse, для прежнего HTTP/1.0 добавить --legacy-http.

```powershell
$before = Get-Date
python experiments/python/event_server.py $lab
$runs = @(Get-ChildItem private -Directory -Filter 'EventLag*' | Where-Object CreationTime -ge $before | Sort-Object Name | Select-Object -ExpandProperty FullName)
python experiments/python/event_lag.py @runs
python experiments/python/observer_replay.py
python experiments/python/observer_preview.py @runs
node experiments/web/verify-observer.cjs
```

Для существующих замеров передать $runs как список сохранённых каталогов. Генератор пишет только агрегаты в private/TradeScope-Observer.html и требует все девять режимов с сопоставимыми парами. В Edge нужен Playwright. Для отдельной сверки архивной MQ-01 на том же счёте скомпилировать [LagAudit](mql5/LagAudit.mq5), выполнить `& .\experiments\run-ping-read.ps1 -LabRoot $lab -HistoryAudit`. Указать $history путём к полученному private/LagAudit*.tsv и выполнить `python experiments/python/event_lag.py @runs --mq $source $observerA $observerB $history` с файлами из LAT-02. Этот режим только читает историю тестовой серии за 18 декабря 2026 года. Новые ордера не создаются.

## LAT-02 · Интервалы исполнения и пинг

[Результаты](../docs/research/ping-results.md) · собрать [Latency Lab](preview/TradeScope-Latency.html) командой `python experiments/python/latency_preview.py`. Проверка экрана через `node experiments/web/verify-latency.cjs` с Playwright и Edge. Пример полностью синтетический.

Для повторения чтений скомпилировать [PingRead](mql5/PingRead.mq5) в MetaEditor на отдельном демостенде B в условиях WARM-07. Только MetaQuotes-Demo, инвесторский доступ, автоматическая торговля отключена. Нужен прежний профиль TradeScopeWarmup. Задать $lab путём к закрытой portable-копии B. Два процесса открываются по очереди и закрываются после чтений.

```powershell
$before = Get-Date
& .\experiments\run-ping-read.ps1 -LabRoot $lab
$trials = @(Get-ChildItem private -Filter 'PingRead*.tsv' | Where-Object LastWriteTime -ge $before | Sort-Object Name | Select-Object -ExpandProperty FullName)
python experiments/python/ping_lab.py @trials
```

При наличии сохранённой серии MQ-01 указать пути к журналу отправителя, двум наблюдателям и журналу терминала A в переменных $source, $observerA, $observerB, $journal. Для проверки архива без запуска MT5 указать в $trials два сохранённых пути LAT-02.

```powershell
python experiments/python/ping_lab.py @trials --mq $source $observerA $observerB
python experiments/python/compare.py $source $observerA $observerB $journal
```

## Разрывы, контроль архива и комиссии

[Результаты WIRE-03, CHECK-02 и POST-02](../docs/research/archive-results.md) · воспроизвести без подключения к терминалу. Из корня проекта собрать [Coverage Lab](preview/TradeScope-Coverage.html) командой `python experiments/python/coverage_preview.py`. Для проверки HTML выполнить `node experiments/web/verify-coverage.cjs` с установленными Playwright и Edge. Два набора тестов и ограничения указаны в [задаче](../docs/tasks/TASK-035-archive.md).

## Два наблюдателя и правки истории

Для сквозного прогона выполните `python experiments/python/flow_lab.py` из корня проекта. [FLOW-01](../docs/research/flow-results.md) связывает входящий журнал, наблюдения и денежный отчёт на синтетических данных.

[DATA-01](../docs/research/revision-results.md) · Для автономного повтора используйте `python experiments/python/revision_cases.py`. Чтобы проверить два TSV одной серии, добавьте `--observers A.tsv B.tsv`. Используются только архивы изолированного демостенда. Для тестов выполните `python -m unittest discover -s experiments/python -p test_revision_store.py`.

## Одиночные отчёты тестера

[IMPORT-01](../docs/research/tester-results.md) · `python experiments/python/tester_import.py report.htm` выводит только статистику. Используйте локальные HTML одиночного теста. `python experiments/python/test_tester_import.py` проверяет автономные примеры и выводит их SHA-256.

## Порядок событий, пробой и замедление

[LAT-01](../docs/research/latency-lab-results.md) · `python experiments/python/latency_cases.py` выводит контрольные окна и интервалы. `python -m unittest discover -s experiments/python -p test_latency_lab.py` запускает тесты.

## Корзины и риск портфеля

[GRID-03 и FLOW-02](../docs/research/restart-results.md) · Из корня запустите `python experiments/python/restart_cases.py` для проверки всех границ, затем `python experiments/python/grid_flow.py` для сверки с историей. Опыты используют только временные SQLite и синтетические входы.

[GRID-04](../docs/research/outage-results.md) · `python experiments/python/outage_cases.py` воспроизводит простой и восстановление операций с последующей загрузкой синтетических цен.

[GRID-05](../docs/research/storage-results.md) · `python experiments/python/storage_cases.py` сравнивает два способа сохранять длинный путь и проверяет итоговые отчёты.

[GRID-06](../docs/research/cold-inventory-results.md) · `python experiments/python/cold_inventory.py` оценивает период при утрате локального снимка из отдельно заданных начальных остатков, последующих исполнений и проверенной истории.

[WARM-02](../docs/testing/warm-restart.md) · `python experiments/python/warm_restart.py` воспроизводит независимую готовность двух инструментов и повтор сверки после изменения истории.

[GRID-01](../docs/research/grid-results.md) · `python experiments/python/basket_cases.py` выводит эталон. `python experiments/python/risk_preview.py` собирает отдельный [HTML](preview/TradeScope-Risk.html). `node experiments/web/verify-risk.cjs` проверяет экран в Edge при установленном Playwright. `python -m unittest discover -s experiments/python -p test_basket_lab.py` запускает тесты.

## Восстановление и альтернативные выходы

[STUDY-01](../docs/research/recovery-study-results.md) · `python experiments/python/recovery_cases.py` выводит контрольную серию. `python -m unittest discover -s experiments/python -p test_recovery_lab.py` проверяет цензурирование, повторяемость и выходы.

## Версии и сравнение с тестером

[VER-01](../docs/research/version-results.md) · `python -m unittest discover -s experiments/python -p test_deployment_lab.py` использует синтетические байты настроек и отдельные тестовые позиции.

## Эксплуатация и приёмка

[OPS-01](../docs/research/ops-results.md) · `python experiments/python/ops_lab.py` создаёт и восстанавливает временную копию. `python -m unittest discover -s experiments/python -p test_ops_lab.py` выполняет восемь проверок. Используются только синтетические данные.

## Денежный путь позиции

[PATH-01](../docs/research/path-results.md) · `python -m unittest discover -s experiments/python -p test_position_path.py` проверяет время в убытке и удержание прибыли.

## Издержки исполнения

[TCA-01](../docs/research/tca-results.md) · `python -m unittest discover -s experiments/python -p test_execution_costs.py` проверяет компоненты отклонения и долю отказов без подключения к терминалу.

## Срезы истории

[PROJ-01](../docs/research/projection-results.md) · `python -m unittest discover -s experiments/python -p test_history_projection.py` запускает автономный повтор импорта на временных базах SQLite.

## Конверт и подтверждения

[WIRE-01](../docs/research/protocol-results.md) · `python experiments/python/protocol_lab.py` печатает контрольное сообщение и ответ. Команда `python -m unittest discover -s experiments/python` запускает тесты, в том числе два обрыва собственных дочерних процессов во временных каталогах. Подключение к MT5 не требуется.

## Автономные файлы TradeScope

[HTML-01](../docs/research/preview-results.md) · Собрать [обзор](preview/TradeScope.html) и [отчёт](preview/TradeScope-Report.html) командой `python experiments/python/offline_preview.py`. Проверка данных — `python -m unittest discover -s experiments/python -p test_offline_preview.py`. Для проверки в браузере нужны Node.js, установленный модуль playwright и Edge. Создайте локальный каталог private для снимков и выполните `node experiments/web/verify.cjs`.

## Локальный MCP установленного MT5

[mt5-mcp.ps1](mt5-mcp.ps1) работает в PowerShell 7 от имени пользователя Windows, который сохранил ключ. Для первичной записи и смены ключа выберите Save. Ввод скрыт. Файл `private/mt5-mcp.local.json` содержит адрес и шифротекст Windows DPAPI. Файл исключён из Git. Check проверяет чтение без вывода ключа. После смены ключа в терминале повторите Save.

```powershell
./experiments/mt5-mcp.ps1 -Mode Save
./experiments/mt5-mcp.ps1 -Mode Check
./experiments/mt5-mcp.ps1 -Mode List
./experiments/mt5-mcp.ps1 -Mode Inspect
./experiments/mt5-mcp.ps1 -Mode Charts
```

Для трёх последних команд нужен открытый MT5 с запущенным внутренним MCP. Скрипт проверяет владельца порта 22346 и подпись установленного terminal64.exe. Адрес привязан к 127.0.0.1. List перечисляет инструменты, Inspect показывает параметры четырёх методов чтения, Charts запрашивает только список локальных графиков и возвращает их число. Глобальная конфигурация Codex не требуется. Скрипт ограничен чтением. Сам токен может предоставлять более широкие права.

## Пассивная проверка MQL5 VPS

[TradeScopeVpsProbe.mq5](mql5/TradeScopeVpsProbe.mq5) пишет в журнал только на виртуальном терминале MetaQuotes-Demo. Локальный экземпляр печатает сообщение об ожидании. После подключения на VPS программа выдаёт начальную отметку, семь промежуточных и завершение. Окно наблюдения 120 секунд, шаг отчёта 15 секунд, период таймера 1 секунда. На подключение отведено до 90 секунд после инициализации. В конце выключается таймер, программа остаётся на графике. При новом запуске создаётся новая серия.

1. Скомпилировать в MetaEditor, открыть отдельный профиль с единственным графиком и этим экспертом. Проверить демосчёт, список графиков и назначение хостинга. Не переносить DemoSource или измерители локального стенда. Миграция меняет состав удалённого окружения.
2. После миграции экспертов получить через вкладку VPS журнал экспертов виртуальной платформы. Журнал терминала нужен отдельно для сверки загрузки и подключения. Обычный локальный журнал не служит подтверждением удалённого запуска.
3. Передать [анализатору](python/vps_report.py) один или несколько локальных журналов экспертов виртуального терминала в UTF-16LE. Например, для файла, помещённого в private, выполнить команду ниже.

```powershell
python experiments/python/vps_report.py private/vps-experts.log
```

Метку TSVPS1 сопровождают идентификатор серии, номер и тип отметки, сборка, признак VPS, время с начала в мс, соединение, доступность последней котировки, число вызовов таймера после старта, наибольший интервал в мс, счётчики OnTick, транзакций, REQUEST и DEAL_ADD, память в МБ. Равные повторные строки при перекрытии выгрузок считаются отдельно. Пропуск, конфликт, смешение сборок внутри серии или неполная запись исключают подтверждение полноты. Наличие котировки не доказывает её свежесть. Даже полная серия подтверждает только доставку диагностических отметок.

## Сохранность файлов на демо-VPS

Для [TradeScopeVpsFiles.mq5](mql5/TradeScopeVpsFiles.mq5) нужны [Spool.mqh](mql5/Spool.mqh) и [RecordDigest.mqh](mql5/RecordDigest.mqh). Последний также нужен при сборке RecoveryProbe. Проба запускается на MetaQuotes-Demo в режиме VPS. Мигрировать только её из отдельного профиля TradeScopeFiles. Для независимого опыта выберите новый каталог Root и пересоберите программу, сохранив предыдущие свидетельства.

1. После первой миграции получить через VPS → Эксперты журнал с тремя отметками before и одной seed. Проверить создание первого набора.
2. Остановить и запустить выделенный демо-хостинг. Проверить сохранность первого набора и создание второго.
3. Сверить целевой демосчёт и профиль, повторить миграцию. Получить журнал экспертов за все три запуска в UTF-16LE. В файле необходимо сохранить порядок строк, включая записи с одинаковым временем.

```powershell
python experiments/python/vps_files.py private/vps-experts.log
```

Для выгрузки от новых записей к старым добавьте --newest-first. Несколько файлов передавайте от старого к новому. evidence_complete показывает полноту наблюдаемых свидетельств, all_preserved — сохранность наборов. При одном запуске или неполных свидетельствах all_preserved равен null. Для воспроизведения [VPS-02](../docs/research/retention-warmup.md) проверьте наличие именно трёх запусков и состав retained для каждого. Вид перехода сверяйте по журналу управления хостингом.

## Проверка прогрева

### WARM-07 · Постоянный таймер и возврат места

[Результаты и ограничения](../docs/research/guard-warm-results.md). Только на изолированной B в условиях WARM-06, при закрытом терминале. В MetaEditor скомпилировать [GuardWarm](mql5/GuardWarm.mq5). Для отдельного аварийного контроля скомпилировать также [GuardFault](mql5/GuardFault.mq5). Эта тестовая сборка намеренно останавливает один измеритель через выход за границу массива. Перед запуском задать $lab и $control как в WARM-06.

```powershell
$before = Get-Date
& .\experiments\run-guard-warm.ps1 -LabRoot $lab
$runs = @(Get-ChildItem private -Directory -Filter 'GuardActive*' | Where-Object CreationTime -ge $before | Sort-Object Name | Select-Object -ExpandProperty FullName)
python experiments/python/guard_report.py $control @runs
```

Отдельный контроль на том же стенде. Сверить в журналах экспертов и терминала ошибку массива и снятие GuardFault. Одна метка перед ошибкой не доказывает причину остановки.

```powershell
$before = Get-Date
& .\experiments\run-guard-warm.ps1 -LabRoot $lab -OnlyBlock 1 -FatalProbe
$probe = @(Get-ChildItem private -Directory -Filter 'Fault_GuardActive*' | Where-Object CreationTime -ge $before | Select-Object -ExpandProperty FullName)
python experiments/python/guard_report.py $control @runs --probe @probe
```

### WARM-06 · Динамический допуск и строгие пары

[Результаты и ограничения](../docs/research/priority-queue-results.md). Для выделенной B применяются условия WARM-05. Скомпилировать [QueueWarm](mql5/QueueWarm.mq5). В PowerShell из корня проекта указать в $lab путь к B, в $control каталог Active из LOAD-03.

```powershell
$before = Get-Date
& .\experiments\run-queue-warm.ps1 -LabRoot $lab
$runs = @(Get-ChildItem private -Directory -Filter 'QueueActive*' | Where-Object CreationTime -ge $before | Sort-Object Name | Select-Object -ExpandProperty FullName)
python experiments/python/queue_report.py $control @runs
python experiments/python/queue_preview.py $control @runs
node experiments/web/verify-queue.cjs
```

[Сценарий](run-queue-warm.ps1) выполняет шесть сравнений, чередуя порядок C и D. Для полного отчёта нужны все 12 папок. [Генератор](python/queue_preview.py) создаёт private/TradeScope-Queue.html по [шаблону](web/queue.html). [Браузерная проверка](web/verify-queue.cjs) требует Edge и Playwright. Назначения инструментов заданы для опыта, реальные ордера не открываются.

### WARM-05 · Три варианта запуска десяти графиков

[Результаты и ограничения](../docs/research/stage-warm-results.md). Нужны выделенная демо-копия B, условия LOAD-03, шаблон TradeScopeWarmup и сохранённый каталог Active из LOAD-03. Скомпилировать [StageWarm](mql5/StageWarm.mq5) в каталоге исходника. Из корня проекта в PowerShell указать путь B в $lab и путь к эталону в $control.

```powershell
$before = Get-Date
& .\experiments\run-stage-warm.ps1 -LabRoot $lab
$runs = @(Get-ChildItem private -Directory -Filter 'StageActive*' | Where-Object CreationTime -ge $before | Sort-Object Name | Select-Object -ExpandProperty FullName)
python experiments/python/stage_report.py $control @runs
python experiments/python/stage_preview.py $control @runs
node experiments/web/verify-stages.cjs
```

[Сценарий](run-stage-warm.ps1) выполняет девять последовательных запусков без одновременной работы двух копий B. Для анализа нужны полные три блока в порядке ABC, BCA, CAB. [Генератор](python/stage_preview.py) создаёт private/TradeScope-Warmup.html по [шаблону](web/stages.html). Сырые журналы не включаются в Git. Проверка страницы требует Edge и Playwright.

### WARM-03 · Запуск двух инструментов

[Демопрогон WARM-03 и WARM-04](../docs/research/warm-demo-results.md) · [Независимый запуск](run-warm-replay.ps1) и [сравнение графиков](run-warm-isolation.ps1) предназначены для подготовленного изолированного профиля B. Отдельно компилируйте [WarmIsolation](mql5/WarmIsolation.mq5) рядом с TradeScopeAgent. Для проверки записанных результатов сравнения используйте `python experiments/python/warm_isolation.py private/warmup.tsv private/<папка-прогона>`.

[WARM-03](../docs/research/independent-warm-results.md) · Для сравнения моделей выполнить `python experiments/python/warm_compare.py private/warmup.tsv`. Для проверки журнала [независимой сборки](mql5/IndependentWarmReplay.mq5) добавить `--probe private/independent.tsv` с путём к локальному файлу. В этом формате готовность определяется по каждому символу отдельно.

В [TradeScopeAgent.mq5](mql5/TradeScopeAgent.mq5) отслеживайте поля warm по каждому символу и warm_ready перед первым рабочим окном. Для автономной проверки на историческом диапазоне скомпилируйте [WarmReplay.mq5](mql5/WarmReplay.mq5) рядом с исходником наблюдателя и используйте отдельную portable-копию B с правами инвестора и выключенной автоторговлей. Единственный график EURUSD, второй символ GBPUSD. Диагностическая сборка воспроизводит окно LOAD-02 с ускорением в пять раз и запрашивает закрытие копии после успешной сверки. Анализ сохранённого TSV выполняет функция observer_report из [evidence.py](python/evidence.py).

## Исторические денежные оценки

[MONEY-01](../docs/research/money-results.md) проверяет синтетические версии контрактов, курсы, издержки и частичный выход. Для автономного запуска достаточно Python 3.10+ без MT5.

```powershell
python -m unittest discover -s experiments/python -p test_historical_money.py
python experiments/python/money_cases.py
```

Для отдельной сверки Tickmill-Demo [demo_money.py](python/demo_money.py) использует пакет MetaTrader5 в Windows и может запустить терминал. Укажите выделенную portable-папку H с отключёнными советниками. Нужен инвесторский доступ к демосчёту Hedging USD с двумя десятичными знаками. Логин и пароль вводятся скрыто в интерактивной консоли.

```powershell
.\.venv\Scripts\python.exe experiments/python/demo_money.py "C:\path\to\H"
```

Скрипт сверяет повторные чтения с 01.01.2023, связи сделок с ордерами и баланс. Только при успешной сверке обновляется приватный агрегат private/demo-money.json. При ошибке предыдущий файл может остаться на диске. Скрипт отключается от API, сам терминал нужно закрыть отдельно по завершении опыта.

## День брокера и переход часов

[TIME-01](../docs/research/broker-time-results.md) воспроизводит переходы часов, две выборки истории, расчёт дня, задержки и смену версии. Стандартная библиотека Python 3.10 или новее. По умолчанию используются только синтетические данные.

```powershell
python -m unittest discover -s experiments/python -p test_broker_time.py
python experiments/python/time_cases.py
```

Для отдельной сверки существующих архивов передайте TSV в порядке MQ-01, WARM-01.

```powershell
python experiments/python/time_cases.py private/load/observer-b.tsv private/warmup.tsv
```

В JSON поле synthetic содержит эталоны, observed содержит сводки подключённых строк health в порядке аргументов. Разность TimeCurrent и TimeGMT служит только для диагностики.

## Частичные исполнения и встречные позиции

[POS-02](../docs/research/close-by-results.md) добавляет 24 синтетических среза Close By. В JSON поле observed_cash содержит фактически поступившие проводки операции, pair_net появляется после сверки, posted_lifetime относится ко всей позиции. Идентификаторы владельцев заданы в примере.

```powershell
python experiments/python/close_by_cases.py
python -m unittest discover -s experiments/python -p test_close_by.py
```

[POS-01](../docs/research/position-results.md) воспроизводит синтетические ордера, сделки и снимки позиций. Достаточно стандартной библиотеки Python 3.10 или новее. Терминал не нужен.

```powershell
python -m unittest discover -s experiments/python -p test_positions.py
python experiments/python/position_cases.py
```

В JSON раздел executions содержит интервалы исполнения. В hedges есть цепочки по позициям, снимки, обе выборки истории и проводки. Варианты с суффиксом _gap пропускают один снимок. Цены, деньги и объёмы записаны десятичными строками, неизвестные величины переданы как null.

## Тики с одной меткой времени

[tick_windows.py](python/tick_windows.py) реализует автономный [POC-007](../docs/research/tick-window-results.md). Для эталона и тестов достаточно стандартной библиотеки Python.

```powershell
python -m unittest discover -s experiments/python -p test_tick_windows.py
python experiments/python/tick_windows.py
```

Для дополнительной проверки на сохранённых окнах из одной и той же пары символов используйте файлы WARM-01 и LOAD-02. Необязательный аргумент --earlier добавляет проверку расхождений с более ранним полным снимком того же диапазона.

```powershell
python experiments/python/tick_windows.py --warmup private/warmup.tsv --load private/load/replay.tsv --earlier private/load/observer-b.tsv
```

В JSON поле observed показывает доступные MAE/MFE в пунктах. Поле full остаётся null при разрыве. В history указаны принятые, подтверждённые и ожидающие тики после каждого чтения. Для синтетического теста through измеряется в миллисекундах от открытия позиции.

## Всплески событий без MT5

[burst.py](python/burst.py) выполняет [POC-006](../docs/research/burst-results.md) на детерминированных синтетических данных. Достаточно стандартной библиотеки Python. Запуск из корня проекта в PowerShell 7.

```powershell
python -m unittest discover -s experiments/python -p test_burst.py
python experiments/python/burst.py
```

Для сохранения JSON в существующую папку private можно добавить к последней команде `| Set-Content -Encoding ascii private/burst.json`. Массив cases содержит 15 основных сценариев, bounded — два случая с ограничением очереди. Номера пропусков остаются в missing_ids и после восстановления операций. Время reconciliation_us зависит от компьютера. Числа записей и суммы должны совпадать при каждом запуске. Ошибка сверки прерывает прогон.

## Повтор без MT5

В корне проекта на Python 3.14 достаточно стандартной библиотеки. Первая команда использует синтетические данные. Для второй нужны четыре файла одного прогона, имена в примере условные.

```powershell
python -m unittest discover -s experiments/python -p test_evidence.py
python experiments/python/compare.py private/source.tsv private/observer-a.tsv private/observer-b.tsv private/terminal-a.log
```

[compare.py](python/compare.py) читает TSV UTF-8 из MQL5/Files/TradeScopeLab и журнал терминала A UTF-16LE из logs. Выбирайте одну серию из 72 успешных вызовов в одной сессии, без параллельной торговли и смены счёта. Анализатор сверяет последовательность и завершение, отдельно считает совпадения событий и длительностей. При пропуске или повторе строки длительности проверяйте знаменатель journal.n. В JSON нет логинов, номеров объектов и исходных строк. [evidence.py](python/evidence.py) считает интервалы, кратность тиков и отклонения. Сырые файлы хранить вне Git.

## Состав стенда

- [TradeScopeAgent.mq5](mql5/TradeScopeAgent.mq5) собирает события и тики в A и B. Для повторения серии нужны график EURUSD M1, второй символ GBPUSD и время работы более пяти минут после синхронизации. Префикс `observer_` сохранён для совместимости с архивом.
- [DemoSource.mq5](mql5/DemoSource.mq5) **выполняет демосделки**. Это отдельный контрольный EA для пустой изолированной portable-копии A, на другом графике GBPUSD M1. Не входит в агент. Проверяет окружение, права и режим счёта. До появления одноразового файла `go_<run>.flag` для записи ready ожидает запуска. Перед опытом сверяют роли A/B, отсутствие позиций и заявок. При прерывании проверить остаток вручную. Исходники компилируются по отдельности в MetaEditor.
- [demo.py](python/demo.py) работает с терминалом через MetaTrader5 5.0.6231 под Windows и **может запустить его**. Для A нужен торговый демодоступ, для B и H инвесторский. H собирает историю отдельного демосчёта и при наличии `--logs` сверяет журнал. Ввод данных входа скрыт в интерактивной консоли. Пустая или несогласованная история после подключения требует повторной проверки синхронизации.

Тесты [test_evidence.py](python/test_evidence.py) не импортируют MetaTrader5. Статическая проверка исходника наблюдателя ограничена явными вызовами и зависимостями.

## Локальный HTTPS без MT5

Для [delivery.py](python/delivery.py) и [test_delivery.py](python/test_delivery.py) нужен пакет cryptography. В опыте использовали 50.0.1. Для запуска только анализа терминальных файлов достаточно стандартной библиотеки.

```powershell
python -m unittest discover -s experiments/python
python experiments/python/delivery.py
```

Последняя команда занимает около 100 секунд. Приёмник слушает только 127.0.0.1 на временном порту. Программа создаёт одноразовый сертификат и временную БД SQLite, проверяет сертификат внутри процесса и удаляет файлы стенда после выхода. Настройки доверия Windows и MT5 не меняются.

Выходной JSON содержит попытки в формате [сценарий, начало в секундах от старта, длительность в мс, исход], число уникальных записей, сумму в синтетических центах, счётчики пропусков и размеры очереди в байтах. Сценарий offline намеренно вызывает переполнение. При сверке учитываются записи, принятые в очередь. Пропуски проверяйте отдельно по gaps. Программа не принимает адреса внешних серверов и торговые данные.

## Нагрузка на десять графиков MT5

### LOAD-03 · Десять независимых пар

[Условия и результаты](../docs/research/scale-load-results.md). Нужна подготовленная B со штатным шаблоном TradeScopeWarmup, демосчётом MetaQuotes-Demo, инвесторским доступом и выключенной автоторговлей. [ScaleLoad](mql5/ScaleLoad.mq5) скомпилировать в его каталоге. В PowerShell из корня запустить [сценарий](run-scale-load.ps1) с -LabRoot, указывающим на B, сначала с -Mode Bare, затем с -Mode Active. Дождаться закрытия каждого тестового процесса. В переменные $before и $active подставить выведенные пути к соответствующим локальным папкам в private.

```powershell
python experiments/python/scale_report.py $before $active
python experiments/python/scale_preview.py $before $active
node experiments/web/verify-scale.cjs
```

[Сборка](python/scale_preview.py) создаёт private/TradeScope-Load.html с агрегатами процесса и количествами тиков. Для браузерной проверки нужны Edge и Playwright. [Шаблон](web/scale.html) работает без сети. Сырые журналы, профили и локальный отчёт не включать в Git.

### LOAD-02 · Один сборщик и синтетическая нагрузка

[LoadProbe.mq5](mql5/LoadProbe.mq5) предназначен только для отдельной portable-копии в папке вида `TradeScopeLab_load_<run>\B`. Используйте пустую папку прогона и инвесторское подключение к MetaQuotes-Demo. Оставьте автоторговлю выключенной. Через десять секунд после окончания шестого интервала роль 0 запрашивает закрытие этой тестовой копии. В ней не должно быть других задач.

1. Скомпилируйте LoadProbe в MetaEditor. Установите по одному экземпляру на десять графиков, задав уникальные Role от 0 до 9. Чётные роли используют GBPUSD H1, нечётные EURUSD H1. Роль 0 служит контрольным таймером, 1 читает историю EURUSD и GBPUSD, остальные считают среднее по 64 барам M1 каждые 100 мс.
2. Для эталона возьмите завершённое окно TradeScopeAgent с этими символами. В строке start восьмое поле задаёт начало окна в миллисекундах. Сверьте номер процесса и десять новых записей ready в MQL5/Files/TradeScopeLab. Из PowerShell 7 задайте переменные с путём копии, ID процесса и началом окна. Запустите [замер](measure-load.ps1) в корне проекта.

```powershell
./experiments/measure-load.ps1 -LabRoot $labRoot -TerminalId $terminalId -FirstTickMs $firstTickMs -CpuFile private/cpu.tsv
```

3. После закрытия скопируйте файлы измерений в private/load. [Анализатор](python/load_report.py) работает без MT5.

```powershell
python experiments/python/load_report.py private/load private/cpu.tsv private/observer-b.tsv
```

По умолчанию требуются шесть завершённых интервалов. При прерывании после двух полных интервалов и начале третьего можно добавить `--phases-done 2`. Такой отчёт всегда помечен как неполный. Поле complete отражает завершение сбора, exact_reference — точное совпадение с прошлым снимком, identical_replays — равенство повторов внутри прогона. Интервалы таймера включают работу и ожидание. work_us измеряется до записи диагностической строки.

## WebRequest на одном компьютере

Лабораторный вариант [LoopbackProbe.mq5](mql5/LoopbackProbe.mq5) использует общий код LoadProbe. Для компиляции положите оба исходника рядом. Установите LoopbackProbe вместо LoadProbe на те же десять графиков с теми же ролями. Используйте отдельную тестовую копию B с правами инвестора и выключенной автоторговлей. Длительность после старта 17 минут 15 секунд, затем роль 0 инициирует закрытие копии через 10 секунд.

1. В первой консоли из корня проекта запустите [приёмник](python/loopback.py). Папка private должна существовать. Для каждого нового опыта задавайте новое имя БД.

```powershell
python experiments/python/loopback.py private/loopback.sqlite
```

2. Только в тестовой копии откройте «Сервис → Настройки → Советники», разрешите WebRequest для `http://127.0.0.1:8000`. Убедитесь, что в MQL5/Files/TradeScopeHTTP/http.tsv запрос check получил 200 и true. Файл begin.txt должен отсутствовать. Во второй консоли PowerShell 7 запустите измерение с переменными из предыдущего раздела.

```powershell
./experiments/measure-load.ps1 -LabRoot $labRoot -TerminalId $terminalId -FirstTickMs $firstTickMs -CpuFile private/load-http.tsv -Loopback
```

3. Сохраните файлы из TradeScopeHTTP в private/http и сравните с предыдущим чтением того же диапазона. В последнем аргументе передайте replay.tsv из прогона без сети.

```powershell
python experiments/python/loopback_report.py private/http private/load-http.tsv private/loopback.sqlite private/load/replay.tsv
```

Роль 1 отправляет на /lab только тип пробы, порядковый номер и накопленное число тиков. Один пакет ожидает подтверждения, пока счётчик продолжает расти. Приёмник возвращает подтверждение с точным содержимым после фиксации в SQLite. При повторе идентификатора с другим телом возвращает 409. Параметр --resume предназначен для перезапуска приёмника внутри того же прогона до блока отказов. После подтверждения heartbeat сервер ждёт 10 секунд и завершает работу. Предельное время работы сервера 40 минут.

Это локальная проверка без TLS и авторизации. Не выставляйте этот приёмник в сеть. Файл http.tsv содержит время начала от старта в мс, тело, номер попытки, результат WebRequest, ошибку MT5, длительность в мкс и признак корректного подтверждения. Код 503 в пробе offline имитирует недоступность сервиса при работающем TCP-соединении.

## Проверка перезапуска и первого чтения истории

[RecoveryProbe.mq5](mql5/RecoveryProbe.mq5) использует LocalExchange.mqh и [Spool.mqh](mql5/Spool.mqh). Для опыта нужна отдельная portable-копия B в папке TradeScopeLab_load_<номер>, один график EURUSD и инвесторское подключение к MetaQuotes-Demo. Без VPS, с выключенной автоторговлей. В рабочем терминале процедуру не выполнять. Для повтора используйте новую папку опыта и новую БД.

1. Запустите локальный приёмник в отдельной консоли.

```powershell
python experiments/python/loopback.py private/restart.sqlite --pause-after-loss
```

2. В отдельном профиле TradeScopeRecovery сохраните один график с советником. Папка измерений — MQL5/Files/TradeScopeRecovery этой копии. Задайте переменные $terminal с путём к тестовому terminal64.exe, $folder с путём к папке измерений, $phase с номером запуска 1, 2 или 3. Перед каждым запуском из PowerShell 7 задайте номер без перевода строки и снимите отметку системных часов.

```powershell
Set-Content -LiteralPath (Join-Path $folder 'phase.txt') -Value $phase -Encoding ascii -NoNewline
$start = [Environment]::TickCount64
$process = Start-Process -FilePath $terminal -ArgumentList '/portable','/profile:TradeScopeRecovery' -PassThru
Set-Content -LiteralPath (Join-Path $folder "launch$phase.txt") -Value $start -Encoding ascii -NoNewline
```

3. При первом запуске проверьте разрешение WebRequest для http://127.0.0.1:8000. Программа запишет primed и закроет копию. При втором запуске дождитесь interrupted для № 4, завершения приёмника и проверьте 4 строки в SQLite. Скопируйте три файла ok, три pending, manifest.txt и базу под именем before.sqlite в private/restart-before. В REC-01 завершили принудительно только процесс этой копии, сверив путь, PID и контрольные суммы. Штатное закрытие даёт другой сценарий.
4. Возобновите приёмник и выполните запуск 3. После complete и автоматического закрытия сохраните папку измерений как private/restart-after.

```powershell
python experiments/python/loopback.py private/restart.sqlite --resume
python experiments/python/recovery_report.py private/restart-before private/restart-after private/restart.sqlite
```

Отчёт проверяет фиксированную серию из шести сообщений. Чтение EURUSD и GBPUSD использует прежний диапазон LOAD-02. Для другого диапазона поменяйте константу First и соберите собственный эталон. Проверки отсутствующих и обрезанных файлов выполняются на копиях.

## Раздельные сборщик и отправитель

Обеим программам нужен общий заголовок [Spool.mqh](mql5/Spool.mqh).

Для компиляции в MetaEditor поместите рядом LoadProbe.mq5, [SplitProbe.mq5](mql5/SplitProbe.mq5), [SplitSender.mq5](mql5/SplitSender.mq5) и [LocalExchange.mqh](mql5/LocalExchange.mqh). Этот заголовок нужен и для LoopbackProbe. Запускать нужно только два новых EX5. Роли 0–8 исполняет SplitProbe, роль 9 — SplitSender. Сборщик на графике 1 не включает код отправителя. Схема графиков и ограничения те же, что у LoadProbe. Из восьми фоновых программ остаются семь.

При повторном использовании тестовой portable-копии учитывайте, что при [запуске с /config](https://www.metatrader5.com/ru/terminal/help/start_advanced/start) изменения из интерфейса не записываются в переданный файл. Для сохранения разрешения localhost между сеансами используйте обычный запуск выделенной portable-копии без /config. Проверьте инвесторский доступ и выключенную автоторговлю. Основной терминал и VPS в этом опыте не участвуют.

1. Начните с новой папки TradeScopeSplit в MQL5/Files и новой БД. Запустите приёмник в первой консоли.

```powershell
python experiments/python/loopback.py private/split.sqlite
```

2. После успешного check и десяти отметок ready выполните во второй консоли замер того же окна. Переменные определены в разделе нагрузки. Три прогона занимают 15 минут, затем отводится ещё 15 секунд на завершение и 10 секунд до закрытия тестовой копии.

```powershell
./experiments/measure-load.ps1 -LabRoot $labRoot -TerminalId $terminalId -FirstTickMs $firstTickMs -CpuFile private/load-split.tsv -Split
```

3. Скопируйте все файлы TradeScopeSplit в private/split после закрытия. Для сравнения нужен исходный replay.tsv из LOAD-02.

```powershell
python experiments/python/split_report.py private/split private/load-split.tsv private/split.sqlite private/load/replay.tsv
```

Одна запись в секунду содержит порядковый номер, время от старта в мс и накопленное число тиков. В файл stage.tmp сначала записывается весь пакет. После закрытия файла сборщик публикует его через FileMove под именем pending_<номер>.txt. Отправитель идёт строго по номерам, проверяет точное подтверждение, затем переносит запись в ok_<номер>.txt. Файлы сохраняются для сверки. Стенд ограничен 900 сводками и одним heartbeat. Для нового запуска требуется пустая очередь. Перезапуск процесса с восстановлением очереди и миграция файлов на VPS здесь не проверяются.

## HISTORY-36

[Проверка](../docs/research/history-thresholds-results.md) · В карточке «До первого исполнения» нажмите на ненулевую долю. Для интервалов короче секунды от 500 мс выберите столбец 500–999 в распределении. Из корня с локальными Playwright, Edge, Python 3.14 и Node.js 26 запустите `node prototype/tests/history-overview-browser.cjs`. Без флага предварительного просмотра используются только синтетические данные в памяти.

## HISTORY-37

[Проверка](../docs/research/history-profiles-results.md) · Раскройте «Задержки от 500 мс по Magic и инструментам» и выберите порог в строке. Кнопка «К обзору» возвращает исходный выбор. Из корня с локальными Playwright, Edge, Python 3.14 и Node.js 26 запустите `node prototype/tests/history-overview-browser.cjs`. Без флага предварительного просмотра используются только синтетические данные в памяти.

## HISTORY-38

[Проверка](../docs/research/history-order-quotes-results.md) · Из списка от 500 мс откройте #41 и сравните с #21 на второй странице. Переключатель учебных котировок меняет цены и покрытие, сохраняя список. Из корня с локальными Playwright, Edge, Python 3.14 и Node.js 26 запустите `node prototype/tests/history-overview-browser.cjs`. Без флага предварительного просмотра используются только синтетические данные в памяти.

## HISTORY-39

[Проверка](../docs/research/history-winner-overview-results.md) · В разделе «Прибыльные закрытия» нажмите на строку, чтобы увидеть минимум за всю жизнь. Кнопка «Все прибыльные» показывает рейтинг и причины пропусков. Из корня с локальными Playwright, Edge, Python 3.14 и Node.js 26 запустите `node prototype/tests/history-day-browser.cjs`. Без флага предварительного просмотра используются только синтетические данные в памяти.

## HISTORY-40

[Проверка](../docs/research/history-loss-episodes-results.md) · В рейтинге прибыльных позиций выберите общее время в убытке или самый долгий эпизод. Нажмите на позицию и в разделе «Время и точки пути» перейдите к концу эпизода. Из корня с локальными Playwright, Edge, Python 3.14 и Node.js 26 запустите `node prototype/tests/history-money-browser.cjs`. Без флага предварительного просмотра используются только синтетические данные в памяти.

## HISTORY-41

[Проверка](../docs/research/history-group-costs-results.md) · В диаграмме по Magic или группам выберите «Издержки». Раскройте столбец и позицию, чтобы увидеть комиссии, свопы и сборы по сделкам. Из корня с локальными Playwright, Edge, Python 3.14 и Node.js 26 запустите `node prototype/tests/history-open-browser.cjs`. Без флага предварительного просмотра используются только синтетические данные в памяти.

## HISTORY-42

[Проверка](../docs/research/history-symbols-results.md) · В диаграмме выберите «Символы», раскройте инструмент и владельца. Кнопка «К сделкам» открывает проводки по обоим условиям. Из корня с локальными Playwright, Edge, Python 3.14 и Node.js 26 запустите `node prototype/tests/history-open-browser.cjs`. Без флага предварительного просмотра используются только синтетические данные в памяти.

## HISTORY-43

[Проверка](../docs/research/history-daily-drawdown-results.md) · Откройте «Наблюдаемая просадка счёта» в дневной сводке и нажмите «Минимум» у Equity. Раскроется снимок на 11:59:57.250. Из корня с локальными Playwright, Edge, Python 3.14 и Node.js 26 запустите `node prototype/tests/history-day-browser.cjs`. Без флага предварительного просмотра используются только синтетические данные в памяти.

## HISTORY-44

[Проверка](../docs/research/history-stops-results.md) · В карточке «Пробой уровня» сравните #501 и #502, затем откройте версию уровня у #504 и проверьте причины пропусков у #505–507. Из корня с локальными Playwright, Edge, Python 3.14 и Node.js 26 запустите `node prototype/tests/history-stops-browser.cjs`. Без флага предварительного просмотра используются только синтетические данные в памяти.

## HISTORY-45

[Проверка](../docs/research/history-lab-results.md) · Выберите сводку дня, риск, исполнение или пробой. В каждом примере есть ссылка на каталог. Сверяйте числа на исходном выборе. Это независимые наборы данных. Сборка из корня `python experiments/python/history_lab.py` и сверка `python experiments/python/history_lab.py --check` на Python 3.14 используют только стандартную библиотеку. Откройте `prototype/dist/history-lab/index.html`. Для проверки с локальными Playwright, Edge и Node.js 26 запустите `node prototype/tests/history-lab-browser.cjs`. Генератор не принимает пути к входным данным.

## HISTORY-46

[Проверка](../docs/research/history-window-comparison-results.md) · В примере исполнения откройте «Разобрать окна». Под сводкой спреда выберите покрытие базы, долю окна от 500 мс или исключённые ордера при неполном окне. Из корня с локальными Playwright, Edge, Python 3.14 и Node.js 26 запустите `node prototype/tests/history-shift-browser.cjs`. Без флага предварительного просмотра используются только синтетические данные в памяти.

## HISTORY-47

[Проверка](../docs/research/history-account-change-results.md) · На графике просадки раскройте «Состав снижения», нажмите на проводку #13020 и сверьте ордер #3020. В «Снимках счёта» откройте переходы #3 → #4 и #4 → #5. Из корня с локальными Playwright, Edge, Python 3.14 и Node.js 26 запустите `node prototype/tests/history-day-browser.cjs`. Без флага предварительного просмотра используются только синтетические данные в памяти.

## HISTORY-48

[Проверка](../docs/research/history-response-results.md) · Откройте «Время ответа» из каталога. Сравните #2 в режимах «Только история», «Синхронно» и «Асинхронно». Затем выберите доставку 2 с и терминал B. Из корня с локальными Playwright, Edge, Python 3.14 и Node.js 26 запустите `node prototype/tests/history-lab-browser.cjs`. Предварительно соберите примеры из корня командой `python experiments/python/history_lab.py`.

## HISTORY-49

[Проверка](../docs/research/history-sources-results.md) · В примере «Сводка» раскройте «Состояние источников». Сравните отключение, отсутствие heartbeat и API у A и B. Затем проверьте остаточный разрыв в режиме «После сверки». Из корня с локальными Playwright, Edge, Python 3.14 и Node.js 26 запустите `node prototype/tests/history-day-browser.cjs`. Без флага предварительного просмотра используются только синтетические данные в памяти.

## HISTORY-50

[Проверка](../docs/research/history-levels-results.md) · В примере дня откройте прибыльную #103 и раскройте «Снимки SL и TP». Сравните с открытой #302. Нажмите на частичный выход для сверки объёма. Из корня с локальными Playwright, Edge, Python 3.14 и Node.js 26 запустите `node prototype/tests/history-day-browser.cjs`. Без флага предварительного просмотра используются только синтетические данные в памяти.

## HISTORY-51

[Проверка](../docs/research/history-fill-quotes-results.md) · В «Качестве данных» раскройте «Котировки перед исполнением». Сравните #13010 и #13020. У #11032 нажмите «Открыть тик позиции». Из корня с локальными Playwright, Edge, Python 3.14 и Node.js 26 запустите `node prototype/tests/history-day-browser.cjs`. Без флага предварительного просмотра используются только синтетические данные в памяти.

## HISTORY-52

[Проверка](../docs/research/history-assignments-results.md) · В «Сводке» раскройте «Версии и SET». Перенесите обе границы на 2 января 2024 00:00:05 LAB-UTC и добавьте редакцию. Сравните #103 с исходной записью. Из корня с локальными Playwright, Edge, Python 3.14 и Node.js 26 запустите `node prototype/tests/history-assignments-browser.cjs`. Предварительно соберите комплект командой `python experiments/python/history_lab.py`.

## HISTORY-53

[Проверка](../docs/research/history-archive-results.md) · Из корня выполните `python -m unittest discover -s experiments/python -p test_history_archive.py`, `python experiments/python/history_lab.py` и `node prototype/tests/history-lab-browser.cjs`. Нужны Python 3.14, Node.js 26, локальные Playwright и Edge. В сводке исходного дня раскройте «Состав проведённой суммы» и сравните семь проводок счёта с двумя по OPEN-BUY. При отсутствии покрытия новая сборка прерывается. Только встроенная синтетика.

## HISTORY-54

[Проверка](../docs/research/history-correction-results.md) · Выполните команды [HISTORY-53](#history-53). В `prototype/dist/history-lab/day.html` перейдите к исправленной редакции. Выберите LAB-BUY и откройте #13020 через «Правка комиссии». Сделка остаётся в остальных проводках счёта. Вернитесь к исходной редакции и сравните комиссии. Это статические синтетические страницы, редактировать историю MT5 через них невозможно.

## HISTORY-55

[Проверка](../docs/research/history-revision-reports-results.md) · Из корня выполните `python experiments/python/history_lab.py`, затем `node prototype/tests/history-revision-reports-browser.cjs`. Сценарий требует локальные Playwright и Edge. Восемь синтетических файлов создаются во временной папке и удаляются по завершении. Без отправки и без доступа к профилю владельца.

## HISTORY-56

[Проверка](../docs/research/history-period-archive-results.md) · Выполните команды [HISTORY-53](#history-53). За 1 января сверены 12 торговых строк, за оба дня 19. Сравните проведённую сумму в двух редакциях и проверьте отсутствие вклада при неизвестном начале.

## HISTORY-57

[Проверка](../docs/research/history-position-cutoff-results.md) · Из корня выполните `node --test prototype/tests/history-tools.test.cjs`, `python experiments/python/history_lab.py` и `node prototype/tests/history-lab-browser.cjs`. На срезе 1 января откройте #11031. В карточке #103 две сделки, в полной истории три. Для браузерного прогона нужны Playwright и Edge.

## HISTORY-58

[Проверка](../docs/research/history-period-path-results.md) · Повторите [команды проверки архива](#history-53). На срезе 1 января раскройте тики позиции #103 и сравните MFE на срезе с MFE за всю жизнь. Дневная карточка использует только два тика.

## HISTORY-59

[Проверка](../docs/research/history-period-money-results.md) · [Команды](../docs/tasks/TASK-176-history-period-money.md#проверки). Проверить минимум −25 USD, 2 899 мс убытка и переход от +10 USD на одном лоте к +4 USD проведённых и +6 USD на остатке. Сверить отличие от полной истории.

## HISTORY-60

[Проверка](../docs/research/history-inventory-risk-results.md) · [Команды](../docs/tasks/TASK-177-history-inventory-risk.md#проверки). В описи за 1 января проверить +6 USD, перейти к минимуму −25 USD и сменить фильтр с LAB-BUY на LAB-SELL. Пустой выбор скрывает предыдущий минимум.

## HISTORY-61

[Проверка](../docs/research/history-open-money-results.md) · [Команды](../docs/tasks/TASK-178-history-open-money.md#проверки). Проверить минимум SELL #301 на втором Ask 100,50, конфликт свопа #302 и в отдельном варианте #103 изменение с +10 до +9,50 USD в полночь с итогом +15,50 USD при закрытии.

## HISTORY-62

[Проверка](../docs/research/history-daily-swaps-results.md) · [Команды](../docs/tasks/TASK-179-history-daily-swaps.md#проверки). Открыть #401. Сверить +9,50 USD до и после частичного выхода, +8,60 после второго переноса и +14,60 после закрытия. Проверить исключение пути при неверной дневной разбивке.

## HISTORY-83

[Один сборщик на каталог](../docs/research/history-collector-lock-results.md) · Запускайте один экземпляр tickmill_capture.py для локальной истории v2. Если каталог занят, второй запуск завершится до запроса пароля и подключения. Остановите действующий цикл через Ctrl+C перед сменой режима. Файл history-v2.lock остаётся на месте, удалять его не требуется. Просмотр и проверка базы доступны во время сбора.

## HISTORY-79

[Сохранение версий без открытого просмотра](../docs/research/history-observer-archive-results.md) · При разовом и периодическом сборе отдельного демопрофиля v2 наблюдатель записывает версии в локальную history-v2.sqlite. Для последующего просмотра достаточно одного процесса tickmill_session.py --orders. После ошибки записи не удалять history-v2.json. При следующем запуске его повторный импорт предшествует следующему чтению. Для восстановления из уже записанной базы без запуска терминала используется `python experiments/python/tickmill_dashboard.py --orders --restore`. Если JSON новее базы после сбоя, сначала запустить обычную сборку с `--orders` без `--restore` и затем проверку с `--orders --check`.

## HISTORY-74

[Периодический сбор v2](../docs/research/history-demo-observer-results.md) · Только при отдельном поручении на чтение выделенной закрытой portable-копии H и с теми же проверками инвесторского Tickmill-Demo, что для одиночного снимка. Пример вызова из корня проекта в интерактивной консоли — `python experiments/python/tickmill_capture.py "<путь к H>" --interval 60`. Без параметра выполняется одно чтение. Секунды отсчитываются после завершения цикла. Для просмотра после первой успешной выгрузки в другой консоли выполнить `python experiments/python/tickmill_session.py --orders`. Закрыть процессы через Ctrl+C, после отключения API закрыть копию H.

При потере подключения или смене прав сбор останавливается. При несогласованных данных остаётся предыдущий файл. Время последней проверки в UTC и время снимка могут различаться. Сохранять локальный source.key вместе с профилем. При утрате ключа или смене счёта для нового источника требуется отдельная история. Нельзя перепривязывать старую базу. Автозапуска нет.

## HISTORY-71

Из корня запустите `python experiments/python/tickmill_session.py`. Параметр `--orders` выбирает отдельный профиль v2. Команда запускает только локальный просмотр, сама открывает вкладку и раз в 5 секунд проверяет соответствующую выгрузку. Второй процесс с `--watch` не нужен. Для остановки нажмите Ctrl+C. После закрытия вкладки, её ручной перезагрузки или истечения восьми часов остановите процесс и запустите заново.

Оставьте свободным порт 18765 на 127.0.0.1. Ссылка запуска содержит временный ключ во фрагменте и предназначена только для локальной вкладки. Не пересылайте её. Вкладка удаляет фрагмент из адресной строки. Самостоятельный HTML по-прежнему работает офлайн. Настройки файла и локального просмотра разделены браузером.

В режиме просмотра запрос версии повторяется каждые две секунды. В начале обзора новый проверенный результат появляется автоматически. Для раскрытой детализации, прокрученного отчёта и других разделов доступна кнопка обновления. Закройте карточку или закончите редактирование перед переходом. [Проверка и ограничения](../docs/research/history-local-viewer-results.md).

## HISTORY-65

Из корня проекта, для одного источника в `private/tickmill`. При первом запуске сборка создаёт локальную `history.sqlite` рядом с `history.json`. Для отдельного профиля v2 добавьте `--orders` к каждой команде.

| Команда | Результат |
|---|---|
| `python experiments/python/tickmill_dashboard.py` | Проверить выгрузку, сохранить срез, выпустить HTML из БД |
| `python experiments/python/tickmill_dashboard.py --check` | Сравнить JSON, все страницы операций в БД и HTML без записи |
| `python experiments/python/tickmill_dashboard.py --restore` | Восстановить страницу из последнего среза без JSON |
| `python experiments/python/tickmill_dashboard.py --watch` | Следить за заменой файла раз в 5 секунд до Ctrl+C. После выпуска обновить вкладку браузера |

Режим ожидания не запускает MT5. При недоступной или противоречивой выгрузке остаётся последняя рабочая страница с прежней датой. В [HISTORY-69](../docs/research/history-shared-days-results.md) повторно используются неизменившиеся дни одного источника. Для измерения объёма на синтетике запустите python experiments/python/tickmill_store_size.py. [Ограничения и объём хранения](../docs/research/history-local-store-results.md).

## HISTORY-64

Из корня запустите `python experiments/python/tickmill_dashboard.py` при наличии `private/tickmill/history.json`. Откройте `private/tickmill/TradeScope-Tickmill.html` локально. Проверка в Edge — `node prototype/tests/history-browser.cjs`. Для отдельного v2 используйте `--orders`. Сборка не запускает терминал. [Результат и ограничения](../docs/research/history-imported-day-results.md).

## HISTORY-63

[Проверка](../docs/research/history-swap-warning-results.md) · [Команды](../docs/tasks/TASK-180-history-swap-warning.md#проверки). Выбрать OPEN-BUY и проверить причину рядом со сверкой. Сменить выбор на OPEN-SELL и убедиться, что предупреждение исчезло.
