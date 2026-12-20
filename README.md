# TradeScope · MetaTrader 5 portfolio analytics

**Which Expert Advisor earned the profit, how much drawdown did it take, and when did order execution slow down?** TradeScope is an offline dashboard prototype for MT5 portfolios. Explore results by EA or group, inspect grid baskets, and follow execution delays down to individual orders. The demo uses synthetic data and supports English and Russian. Research notes and specifications are in Russian.

TradeScope показывает вклад советников в результат счёта, просадку сеточных корзин и задержки исполнения. Исходный код советников для анализа не требуется. **Проект в разработке.** Доступны автономный прототип и эксперименты с историей MT5. Рабочий сервер и постоянный мониторинг пока не развёрнуты.

![TradeScope dashboard showing synthetic EA performance, portfolio drawdown and execution time](docs/prototype/dashboard.png)

## Quick start · Запуск демо

Use Node.js to build a standalone HTML file. No npm install, terminal connection or account credentials are required. Open `prototype/dist/TradeScope-Demo.html` in your browser and choose **EN** for English.

```sh
git clone https://github.com/5nail000/TradeScope.git
cd TradeScope
node prototype/scripts/build.cjs
```

Откройте `prototype/dist/TradeScope-Demo.html` в браузере. В блоке «Вклад» выберите советника и проверьте его операции. Перейдите к риску корзины или откройте «Исполнение», чтобы изучить задержки. Все данные примера синтетические.

| Что попробовать | Где посмотреть |
|---|---|
| Проверить результат дня и состав группы | [Интерактивная сводка](prototype/README.md) · [Маршрут по экрану](docs/prototype/daily-route.md) |
| Сравнить BUY и SELL в сетке | [Расчёт риска корзин](docs/research/grid-results.md) |
| Различить одиночную задержку и сдвиг медианы | [Учебные серии исполнения](docs/research/history-shift-results.md) |
| Сравнить расчёт MAE/MFE по тикам и минутным экстремумам | [Эксперимент с точностью и временем расчёта](docs/research/adaptive-excursion-results.md) |

> **Demo safety.** The HTML demo works offline. The separate lab program `experiments/mql5/DemoSource.mq5` can place demo orders. Use an isolated demo terminal for MT5 experiments.
>
> Для просмотра дашборда запускать MT5 не нужно. Стендовая программа `DemoSource.mq5` отправляет тестовые заявки. Эксперименты с терминалом проводите только на отдельном демостенде.

## С чего начать

| Задача | Документ |
|---|---|
| Продолжить работу | [Статус и следующая задача](PROJECT_STATUS.md) |
| Подготовиться к аудиту | [Проверенные связи и открытые вопросы](docs/audits/readiness.md) |
| Проверить исправления | [Все 23 замечания](docs/audits/dialog-014-followup.md) |
| Проследить результат дня | [Маршрут прототипа](docs/prototype/daily-route.md) |
| Понять назначение, исходные условия и ограничения | [Контекст проекта](PROJECT_CONTEXT.md) |
| Разобраться в источниках данных и рисках | [Первичный архитектурный анализ](docs/research/initial-architecture-review.md) и [источники](docs/research/references.md) |
| Подготовить демостенд и проверить наблюдаемость | [Возможности MT5](docs/research/mql5-limitations.md) и [19 протоколов](docs/research/technical-experiments.md) |
| Уточнить границы экспериментов и открыть проект архитектуры | [Ограничения](docs/research/dialog-005-gates.md) · [Компоненты](docs/specification/05-system-architecture.md) · [Протокол](docs/specification/09-event-protocol.md) |
| Найти требование или проверить расчёт | [Индекс спецификации](docs/specification/00-index.md) |
| Изучить риск сеток и портфеля | [Risk Lab · синтетический сценарий](experiments/preview/TradeScope-Risk.html) · [Результаты](docs/research/grid-results.md) |
| Изучить денежные расчёты и время исполнения | [Каталог метрик](docs/analytics/metric-catalog.md) · [Проверка TCA](docs/research/tca-results.md) |
| Увидеть последовательность работ и границы MVP | [Дорожная карта](ROADMAP.md) |
| Начать задачу в Cursor или Codex | [Правила для агентов](AGENTS.md) |
| Узнать, что изменилось | [История изменений](CHANGELOG.md) |

## Структура репозитория

| Путь | Назначение |
|---|---|
| `experiments/mql5/`, `experiments/python/` | Изолированные проверки возможностей терминала и сверка результатов |
| `docs/` | Спецификация, методы расчёта, результаты экспериментов и решения по архитектуре |
| `prototype/` | Исходники и тесты автономной демонстрации |
| `experiments/preview/` | Ранние автономные примеры, включая [отчёт по одной группе](experiments/preview/TradeScope-Report.html) |

Настоящие выгрузки и журналы держите отдельно от репозитория. Для локальных входных файлов предусмотрен исключённый из Git каталог `private/`. Перед публикацией отчёта проверяйте его содержимое отдельно.

Сборка демо и просмотр примеров не требуют приватных файлов. [Контрольные примеры](docs/prototype/standalone-checks.md) описывают проверку автономной страницы.
