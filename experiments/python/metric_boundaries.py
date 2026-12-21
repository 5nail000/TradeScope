"""Synthetic audit controls. All amounts and prices are Decimal, all times ms."""
from dataclasses import dataclass
from decimal import Decimal as D

ZERO = D(0)


@dataclass(frozen=True)
class AccountMark:
    ms: int
    balance: D
    equity: D
    cash_flow: D = ZERO  # signed external change since preceding mark


def account_drawdowns(marks, *, max_age_ms, covered):
    """The first mark is the baseline. Coverage includes the complete flow ledger."""
    if not marks or max_age_ms<0 or marks[0].cash_flow!=0:
        raise ValueError("Invalid baseline")
    peaks,observed = {},{}
    cash = ZERO
    previous = marks[0].ms
    complete = covered is True
    for row in marks:
        if row.ms<previous or not all(v.is_finite() for v in (row.balance,row.equity,row.cash_flow)):
            raise ValueError("Invalid account mark")
        complete &= row.ms-previous<=max_age_ms
        previous = row.ms
        cash += row.cash_flow
        for key,x in (("balance",row.balance),("equity",row.equity),
                      ("adjusted_balance",row.balance-cash),("adjusted_equity",row.equity-cash)):
            peaks[key] = max(peaks.get(key,x),x)
            observed[key] = max(observed.get(key,ZERO),peaks[key]-x)
    return dict(observed=observed,confirmed=observed.copy() if complete else None)


@dataclass(frozen=True)
class PriceMark:
    ms: int
    bid: D
    ask: D
    point: D | None
    flags: int = 0


def excursions(marks, side, entry, *, stop=None, ordered=True, covered=True):
    """Independent extrema in price units and contemporaneous symbol points."""
    if side not in ("BUY","SELL") or entry<=0:
        raise ValueError("Invalid opening")
    sign = 1 if side=="BUY" else -1
    risk = None if stop is None or stop<=0 else sign*(entry-stop)
    gaps, prices, points = [], [], []
    last = -1
    for index,m in enumerate(marks):
        if m.ms<last:
            raise ValueError("Out of order")
        last = m.ms
        if not m.bid.is_finite() or not m.ask.is_finite() or m.bid<=0 or m.ask<m.bid:
            gaps.append((index,m.ms,m.flags,"no_quote"))
            continue
        price = m.bid if sign==1 else m.ask
        change = sign*(price-entry)
        prices.append((change,index,m.ms,price))
        if m.point is None or m.point<=0:
            gaps.append((index,m.ms,m.flags,"no_point"))
        else:
            points.append((change/m.point,index,m.ms,price))

    def extremes(values):
        if not values:
            return None
        def extreme(direction):
            v,index,ms,price = max(values,key=lambda row:direction*row[0])
            return dict(value=max(ZERO,direction*v),index=index if direction*v>0 else None,
                        ms=ms if direction*v>0 else None,price=price if direction*v>0 else None)
        return dict(mae=extreme(-1),mfe=extreme(1))

    reliable = covered is True and ordered is True and bool(marks)
    price_path = extremes(prices) if reliable and len(prices)==len(marks) else None
    scaled = extremes(points) if reliable and len(points)==len(marks) else None
    share = price_path["mae"]["value"]/risk if price_path and risk and risk>0 else None
    return dict(price=price_path,points=scaled,stop_fraction=share,gaps=gaps,
                observed_price=extremes(prices),observed_points=extremes(points))
