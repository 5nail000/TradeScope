"""Fixed example for TEST-GRID-001. Two symbols, two EAs, three concurrent cycles."""
from dataclasses import replace
from decimal import Decimal as D
import json

from basket_lab import Fill, Frame, Quote, replay

CONTRACTS = {"X":D(100), "Y":D(100)}


def trade(ticket, position, side, lots, price, *, profit=None, actor="Grid", magic=42, symbol="X", fee="0"):
    return Fill("LAB",ticket,position,symbol,actor,magic,side,"in" if profit is None else "out",
                D(lots),D(price),D(profit or "0"),D(fee))


def frames():
    def point(ms, x, y, *fills):
        # Zero spread only for this arithmetic fixture. Bid/Ask are tested separately.
        return Frame(ms,{"X":Quote(ms,D(x),D(x)), "Y":Quote(ms,D(y),D(y))},fills)

    trend = dict(actor="Trend", magic=99, symbol="Y")
    return [
        point(0,100,50, trade("1","B1","BUY","1",100),trade("2","S1","SELL","1",100),
              trade("3","T1","BUY","1",50,**trend)),
        point(100,99,51,trade("4","B2","BUY","2",99)),
        point(200,98,52),
        point(300,"100.60","50.80",trade("5","B1","SELL","0.4","100.60",profit="24",actor="Manager",magic=77)),
        point(400,"99.50","51.20"),
        point(500,99,"51.50",trade("6","B1","SELL","0.6",99,profit="-60")),
        point(580,"99.60","51.60",trade("7","B2","SELL","2","99.60",profit="120")),
        point(700,101,49),
        point(800,"99.50","50.20",trade("8","S1","BUY","1","99.50",profit="50"),
              trade("9","T1","SELL","1","50.20",profit="20",**trend)),
    ]


# The longest gap in the nine synthetic frames is 580 to 700 ms.
FIXTURE_AGE_MS = 120


def run(items=None, *, age=FIXTURE_AGE_MS):
    return replay("LAB",frames() if items is None else items,CONTRACTS,max_age_ms=age)


def report():
    baseline = run()
    rows = frames()
    rows[3] = replace(rows[3],gaps=("Y",))
    partial = run(rows)
    return dict(synthetic=True,currency="USD",baseline=baseline,partial_portfolio=partial["portfolio"])


if __name__ == "__main__":
    print(json.dumps(report(),default=str,indent=2))
