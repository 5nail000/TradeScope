# ![Praxis — Trading · MetaTrader 5 portfolio analytics](docs/assets/performance-en.svg)

**[Quick start](#quick-start)**　·　[Dashboard walkthrough](docs/prototype/daily-route.md)　·　[Metrics](docs/analytics/metric-catalog.md)　·　[Status](PROJECT_STATUS.md)　·　[Русский](README.md)

**Every position is closed. The account is in profit. What happened between entry and exit?**

**Praxis Trading (PT)** is the MetaTrader 5 portfolio analytics project in the Noema ecosystem. Use the dashboard to compare contributions from Expert Advisors (EAs), investigate drawdowns and trace a daily result down to an individual order fill.

The current prototype runs offline on synthetic data. No account connection is required. A production server and continuous monitoring have not been deployed. The interface and demo file still use the project's former name, **TradeScope**.

## What a $154 profit can hide

In the [GRID-01 simulation](docs/research/grid-results.md), both EAs finished in profit. Grid earned 134 USD and Trend earned 20 USD. Here is how their combined result changed while the positions were open.

![Synthetic GRID-01 portfolio. The result fell from +400 USD at 300 ms to −116 USD at 700 ms, a drawdown of 516 USD. It recovered to +154 USD at 800 ms.](docs/assets/drawdown.svg)

Between 300 and 700 ms the portfolio fell from **+400 to −116 USD**. Grid lost 336 USD over that interval and Trend lost 180 USD. Together they accounted for a **516 USD drawdown**.

Why do the individual drawdowns add up to **636 USD**? Trend peaked earlier, at 200 ms. It had already lost 120 USD by the time the portfolio peaked. Those 120 USD count toward Trend’s drawdown, but they fall outside the portfolio’s peak-to-trough interval.

## Quick start

The demo requires Node.js to build. No packages, MT5 installation or account credentials are needed.

```sh
git clone https://github.com/5nail000/Praxis-Trading.git "Praxis Trading"
cd "Praxis Trading"
node prototype/scripts/build.cjs
```

Open `prototype/dist/TradeScope-Demo.html` in your browser. Select **EN** at the top if the dashboard opens in Russian.

1. **Check the figure on the cover.** In **Overview**, select **Lab B** and **7 D**. The **Realized net** card should show **+123.61 USD**.
2. **Explore the drawdown.** Choose **Risk → Grids and portfolio → Portfolio** to open the separate GRID-01 example. Compare 300, 700 and 800 ms in **Base** mode.
3. **Test for missing data.** Switch to **Y gap**. Missing quotes make the portfolio’s maximum drawdown impossible to determine. The dashboard now displays **`N/A`**.

## From a daily result to a trade

In **Overview**, select an EA under **Contribution** to inspect its transactions. Open **Execution** to find orders with longer delays. The screenshot shows the default 30-day view of the synthetic Lab A account.

![TradeScope dashboard with synthetic Lab A data showing cumulative results, EA contributions, drawdown and execution time.](docs/prototype/dashboard.png)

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
