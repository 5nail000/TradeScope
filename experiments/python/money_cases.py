"""Independent synthetic oracles for POC-010, amounts in USD unless specified."""
from dataclasses import asdict, replace
from datetime import datetime, timezone, timedelta
from decimal import Decimal as D
import json
from types import SimpleNamespace

from historical_money import Rate, Spec, excursions, mark, reconcile, usd
from position_cases import events, ACCOUNT, B
from position_replay import Book
from tick_windows import fixture

BEGIN, CUT, END = (datetime(2026, m, 1, tzinfo=timezone.utc) for m in (1, 4, 7))
OLD = Spec(BEGIN, CUT, "LAB-1", "LAB", D(100), "EUR", D(".01"), D(".1"))
NEW = replace(OLD, start=CUT, end=END, source="LAB-2", contract=D(200))
FX1 = Rate(BEGIN, CUT, "FX-1", "EUR", "USD", D("1.10"))
FX2 = replace(FX1, start=CUT, end=END, source="FX-2", value=D("1.20"))
USD_SPEC = replace(OLD, currency="USD", source="LAB-USD")


def estimate(at, specs=(OLD, NEW), rates=(FX1, FX2)):
    return mark(at, "LAB", "BUY", D(100), D("100.50"), D("100.52"), D(1), specs, rates)


def postings():
    opening = SimpleNamespace(ticket=1, type="buy", profit=0, commission=-1, swap=0, fee=0)
    closing = SimpleNamespace(ticket=2, type="sell", profit=24, commission=-1, swap=-1, fee=D("-0.50"))
    return reconcile([opening, closing, opening], D("20.50"), trade_types=("buy", "sell"), credit_type="credit")


def partial(specs=(USD_SPEC,), rates=()):
    position = Book(ACCOUNT, events(None)).at(710)[B]
    remaining = mark(BEGIN + timedelta(milliseconds=710), "LAB", position.side, position.average,
                     D("100.50"), D("100.52"), position.volume, specs, rates)
    floating = remaining["gross_usd"]
    return dict(realized=position.realized, residual=remaining,
                total=position.realized + floating if floating is not None else None,
                snapshot_difference=usd(floating) - D("30.00") if floating is not None and specs == (USD_SPEC,) else None)


def path(*, gap=False):
    ticks = fixture(False)
    if gap:
        ticks.pop(3)
    marks = [mark(BEGIN + timedelta(milliseconds=ms), "LAB", "SELL", D(100), D(bid), D(ask),
                  D(1), [USD_SPEC], []) for ms, bid, ask in ticks]
    return dict(marks=marks, **excursions(marks, complete=not gap))


def report():
    return dict(synthetic=True, formula="LAB-linear-v1", rounding="USD 0.01 HALF_UP on final total",
                specs=[asdict(x) for x in (OLD, NEW, USD_SPEC)], rates=[asdict(x) for x in (FX1, FX2)],
                old=estimate(BEGIN), new=estimate(CUT), no_rate=estimate(BEGIN, rates=[FX2]),
                no_spec=estimate(BEGIN, specs=[NEW]), costs=postings(), partial=partial(),
                missing_conversion=partial([OLD]), sell=path(), gap=path(gap=True))


if __name__ == "__main__":
    print(json.dumps(report(), default=str, indent=2))
