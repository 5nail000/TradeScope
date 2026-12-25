# Praxis Trading · MetaTrader 5 portfolio analytics

[Русская версия](README.md)

**Which Expert Advisor made a profit? How much drawdown did it take? When did order execution slow down?** Praxis Trading (formerly TradeScope) is an interactive, offline dashboard prototype for MetaTrader 5 portfolios. Explore results by EA or group, grid basket risk, and execution delays down to individual orders. The demo uses synthetic data and does not require an account or a connection to a trading terminal.

**This project is under development.** A dashboard prototype and research material are available. A production server and continuous monitoring have not been deployed.

![TradeScope dashboard showing Expert Advisor performance with synthetic data](docs/prototype/dashboard.png)

## Quick start

Node.js is required to build the demo. No packages, terminal connection, or account credentials are needed.

```sh
git clone https://github.com/5nail000/Praxis-Trading.git "Praxis Trading"
cd "Praxis Trading"
node prototype/scripts/build.cjs
```

Open `prototype/dist/TradeScope-Demo.html` in your browser. Use the **RU** button at the top to switch to Russian. Select an Expert Advisor in the contribution panel to inspect its transactions. Open **Risk** to explore grid baskets or **Execution** to compare order timings.

## Where to start

| Topic | Material |
|---|---|
| Daily result and group membership | [Interactive prototype](prototype/README.md) · [Dashboard walkthrough](docs/prototype/daily-route.md) |
| BUY and SELL basket risk | [Grid risk calculation](docs/research/grid-results.md) |
| A single slow order and a median shift | [Execution timing examples](docs/research/history-shift-results.md) |
| MAE/MFE accuracy and calculation speed | [Adaptive excursions experiment](docs/research/adaptive-excursion-results.md) |
| Requirements and calculation methods | [Specification index](docs/specification/00-index.md) · [Metric catalogue](docs/analytics/metric-catalog.md) |
| MT5 platform research | [Data availability](docs/research/mql5-limitations.md) · [Experiment register](docs/research/technical-experiments.md) |
| Roadmap and current status | [Roadmap](ROADMAP.md) · [Project status](PROJECT_STATUS.md) |

## Repository contents

| Directory | Contents |
|---|---|
| `prototype/` | Standalone dashboard source and tests |
| `experiments/python/` | MT5 import and calculation checks using historical and synthetic data |
| `experiments/mql5/` | Isolated Expert Advisors and scenarios for testing MT5 behaviour |
| `experiments/preview/` | Earlier standalone examples |
| `docs/` | Requirements, calculation methods, research findings, and design decisions |
| `.cursor/rules/` | Project working rules |

## Data and the demo environment

The HTML dashboard works offline and contains synthetic data. MetaTrader 5 is not needed to view it. The separate lab program `experiments/mql5/DemoSource.mq5` can send test orders. Run it only in an isolated demo terminal. Keep real exports and terminal logs local and outside Git. The local `private/` directory is excluded from publication.

## License

Praxis Trading is distributed under the [Apache License 2.0](LICENSE). The license permits use, modification, and redistribution subject to its terms. It includes an express patent grant from contributors and does not grant trademark rights. Include a copy of the license and retain applicable notices when distributing copies or derivative works.

## Maintainer and contributions

The project is maintained by [@5nail000](https://github.com/5nail000). Research notes and technical documentation are primarily written in Russian. Please use GitHub Issues for questions and suggestions.

Before submitting changes, check that they contain no trading credentials, private exports, SET files, or terminal logs.
