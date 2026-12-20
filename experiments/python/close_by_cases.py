"""POS-02. Synthetic linear USD positions. No terminal access."""
from dataclasses import replace
from decimal import Decimal as D
import json

from position_cases import ACCOUNT, B, S, events
from position_replay import Book, close_by_view

OWNERS = {B: "Alpha", S: "Beta"}


def sample(primary=B, buy="1", sell="1", split=False, sell_price="102"):
    """Build independent entries, a third manager's order and the observed deal ledger."""
    template = events(primary)
    prices = {B: D("100"), S: D(sell_price)}
    size = {B: D(buy), S: D(sell)}
    opening = []
    for i, key in enumerate((B, S)):
        opening.extend([replace(template[2*i], volume=size[key]),
                        replace(template[2*i+1], price=prices[key], volume=size[key], magic=42+i)])
    amount = min(size.values())
    order = replace(template[-3], volume=amount)
    rows = []
    for d in template[-2:]:
        pieces = (amount*D(".4"), amount*D(".6")) if split and d.position == B else (amount,)
        for i, quantity in enumerate(pieces):
            profit = (prices[S]-prices[B])*D("100")*quantity if d.position == primary else D(0)
            rows.append(replace(d, id=f"{d.id}-{i}", price=prices[S if d.position == B else B],
                                ms=900+i, volume=quantity, profit=profit))
    return opening, order, rows


def summary():
    for buy, sell in (("1", "1"), ("1", ".6"), (".6", "1")):
        for main in (B, S):
            for split in (False, True):
                opening, order, rows = sample(main, buy, sell, split)
                before = Book(ACCOUNT, opening).at(899)
                for stage, observed in (("late", rows[:-1]), ("full", rows)):
                    yield dict(buy=buy, sell=sell, primary=main, split=split, stage=stage,
                               **close_by_view(order, observed, before, OWNERS))


if __name__ == "__main__":
    print(json.dumps(list(summary()), default=str, indent=2))
