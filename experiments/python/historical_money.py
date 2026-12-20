"""POC-010. Linear synthetic marks and reconciliation of posted USD amounts."""
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal as D, ROUND_HALF_UP

ZERO = D(0)
CENT = D("0.01")


def usd(value):
    return value.quantize(CENT, rounding=ROUND_HALF_UP) if value is not None else None


@dataclass(frozen=True)
class Spec:
    start: datetime
    end: datetime
    source: str
    symbol: str
    contract: D
    currency: str
    price_step: D
    lot_step: D
    mode: str = "linear"


@dataclass(frozen=True)
class Rate:
    start: datetime
    end: datetime
    source: str
    base: str
    quote: str
    value: D  # units of quote per base, effective rate supplied for this scenario


def active(items, at):
    if at.tzinfo != timezone.utc:
        raise ValueError("Expected a confirmed UTC instant")
    matches = []
    for item in items:
        if (item.start.tzinfo != timezone.utc or item.end.tzinfo != timezone.utc
                or item.start >= item.end or not item.source):
            raise ValueError("Invalid source period")
        if item.start <= at < item.end:
            matches.append(item)
    if len(matches) > 1:
        raise ValueError("Conflicting historical inputs")
    return matches[0] if matches else None


def mark(at, symbol, side, entry, bid, ask, lots, specs, rates):
    """Single open leg. Positive = gain. No implied fees or calendar extrapolation."""
    if side not in ("BUY", "SELL") or lots <= 0 or bid > ask or bid <= 0 or entry <= 0:
        raise ValueError("Invalid side, quantity or quote")
    price = bid if side == "BUY" else ask
    move = price - entry if side == "BUY" else entry - price
    result = dict(at=at, symbol=symbol, side=side, lots=lots, price=price, move=move,
                  spec=None, rate=None, currency=None, native=None, gross_usd=None)
    spec = active((s for s in specs if s.symbol == symbol), at)
    if spec is None:
        return dict(result, state="missing_spec")
    result.update(spec=spec.source, currency=spec.currency)
    if spec.mode != "linear":
        return dict(result, state="unsupported_mode")
    if min(spec.contract, spec.price_step, spec.lot_step) <= 0 or not spec.currency:
        raise ValueError("Invalid specification")
    if lots % spec.lot_step or price % spec.price_step:
        raise ValueError("Off-grid volume or close quote")
    native = move * lots * spec.contract
    result.update(native=native)
    if spec.currency == "USD":
        return dict(result, gross_usd=native, state="identity")
    pair = {spec.currency, "USD"}
    rate = active((r for r in rates if {r.base, r.quote} == pair), at)
    if rate is None:
        return dict(result, state="missing_rate")
    if rate.value <= 0:
        raise ValueError("Non-positive FX rate")
    direct = rate.base == spec.currency
    return dict(result, rate=rate.source, gross_usd=native * rate.value if direct else native / rate.value,
                state="multiply" if direct else "divide")


def excursions(marks, *, complete=True):
    """Ordered constant-volume fixture with no costs. Preserve signed unrounded path."""
    if any((a["symbol"], a["side"], a["lots"]) != (b["symbol"], b["side"], b["lots"])
           or a["at"] > b["at"] for a, b in zip(marks, marks[1:])):
        raise ValueError("Expected ordered marks of one constant-volume leg")
    path = [m["gross_usd"] for m in marks]
    if not path or None in path or not complete:
        return dict(path=path, loss=None, gain=None, drawdown=None)
    peak = drawdown = ZERO
    for value in path:
        peak = max(peak, value)
        drawdown = max(drawdown, peak - value)
    return dict(path=path, loss=max(ZERO, -min(path)), gain=max(ZERO, max(path)), drawdown=drawdown)


def reconcile(deals, balance, *, trade_types, credit_type):
    """One USD account, all available history. Keep non-trade postings separate."""
    names = ("profit", "commission", "swap", "fee")
    unique = {}
    totals = {k: ZERO for k in names}
    counts = Counter()
    adjustments = credit = ZERO
    for d in deals:
        values = tuple(D(str(getattr(d, k))) for k in names)
        if not all(v.is_finite() for v in values):
            raise ValueError("Invalid posting")
        item = (d.type, values)
        if d.ticket in unique:
            if unique[d.ticket] != item:
                raise ValueError("Conflicting financial version")
            continue
        unique[d.ticket] = item
        if d.type in trade_types:
            counts["trades"] += 1
            for key, amount in zip(names, values):
                totals[key] += amount
                counts[key] += int(amount != ZERO)
        elif d.type == credit_type:
            credit += sum(values)
            counts["credit"] += 1
        else:
            adjustments += sum(values)
            counts["other"] += 1
    trading = sum(totals.values())
    expected = trading + adjustments
    return dict(records=len(unique), nonzero_and_types=dict(counts), components=totals,
                trading=trading, other=adjustments, credit=credit, calculated=expected,
                balance=balance, difference=usd(expected) - usd(balance))
