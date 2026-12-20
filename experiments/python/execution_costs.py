"""Dialog 008. Synthetic TCA, executable price on the actual transaction side."""
from dataclasses import dataclass
from decimal import Decimal as D

from position_replay import deviation

METHOD = "tca-side-v1"
SIDES = ("BUY","SELL")


@dataclass(frozen=True)
class Quote:
    bid: D
    ask: D
    at: int
    source: str
    ordered: bool = True


@dataclass(frozen=True)
class Fill:
    ticket: str
    volume: D
    price: D
    at: int
    quote: Quote | None


def quote_at(quote, at, side, max_age):
    if quote is None:
        return None, "missing"
    if not quote.ordered:
        return None, "ambiguous"
    if quote.at > at:
        return None, "future"
    if at - quote.at > max_age:
        return None, "stale"
    if not quote.source or quote.bid <= 0 or quote.ask < quote.bid:
        return None, "invalid"
    return (quote.ask if side=="BUY" else quote.bid), "ok"


def breakdown(side, reference, setup_ms, setup_quote, fills, *, max_age_ms, expected_lots):
    """One reconciled set of active fills. expected_lots excludes confirmed cancellations."""
    if side not in SIDES or max_age_ms < 0 or expected_lots <= 0:
        raise ValueError("Invalid order")
    start, reason = quote_at(setup_quote,setup_ms,side,max_age_ms)
    unique = {}
    for f in fills:
        if f.at < setup_ms or f.volume <= 0 or f.price <= 0 or unique.setdefault(f.ticket,f) != f:
            raise ValueError("Invalid execution or conflicting ticket")
    volume = sum((f.volume for f in unique.values()),D(0))
    if volume != expected_lots:
        raise ValueError("Volume mismatch")
    vwap = sum(f.volume*f.price for f in unique.values())/volume
    total = deviation(side,vwap,reference)
    basis = deviation(side,start,reference)
    rows = []
    weighted = D(0)
    feed = setup_quote.source if start is not None else None
    for f in sorted(unique.values(), key=lambda x:(x.at,x.ticket)):
        price, state = quote_at(f.quote,f.at,side,max_age_ms)
        if price is not None:
            if feed is None:
                feed = f.quote.source
            elif f.quote.source != feed:
                price,state = None,"mixed_source"
        rows.append(dict(ticket=f.ticket, quote_state=state, adverse=deviation(side,f.price,price)))
        if price is not None:
            weighted += price*f.volume
    last = weighted/volume if all(r["quote_state"]=="ok" for r in rows) else None
    return dict(method=METHOD, vwap=vwap, lots=volume, adverse=total, setup_state=reason,
                spread=setup_quote.ask-setup_quote.bid if start is not None else None,
                basis=basis, movement=deviation(side,last,start), residual=deviation(side,vwap,last),
                fills=rows)


def rejection_share(rejected_ids, attempts=None):
    """Distinct confirmed request IDs in one cohort and time range."""
    rejected = set(rejected_ids)
    known = None if attempts is None else set(attempts)
    if known is not None and not rejected.issubset(known):
        raise ValueError("Outcomes outside the confirmed population")
    return dict(count=len(rejected), denominator=None if known is None else len(known),
                fraction=D(len(rejected))/len(known) if known else None)
