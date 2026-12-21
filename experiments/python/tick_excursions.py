"""TICKS-04. Re-evaluate constant-entry closed positions against a checked tick window."""
from collections import Counter
from dataclasses import dataclass
from decimal import Decimal as D, InvalidOperation

from metric_boundaries import PriceMark, excursions
from stage_report import check


@dataclass(frozen=True)
class Position:
    key: str
    symbol: str
    side: str
    entry: D
    point: D | None
    opened: int
    closed: int
    # Number of ticks in that millisecond proven to precede the execution.
    # None means that a tie with quotes has not been ordered.
    open_after: int | None = None
    close_after: int | None = None

    def __post_init__(self):
        check(self.key and self.symbol and self.side in ("BUY", "SELL")
              and self.entry.is_finite() and self.entry > 0, "Invalid position")
        check(self.point is None or self.point.is_finite() and self.point > 0, "Invalid point")
        check(type(self.opened) is int and type(self.closed) is int
              and 0 <= self.opened <= self.closed, "Invalid position bounds")
        check(all(n is None or type(n) is int and n >= 0
                  for n in (self.open_after, self.close_after)), "Invalid boundary order")
        if self.opened == self.closed and None not in (self.open_after, self.close_after):
            check(self.open_after <= self.close_after, "Reversed executions")


def quote_value(raw):
    try:
        return D(raw)
    except (InvalidOperation, TypeError):
        return D("NaN")


def evaluate(position, symbol, state, *, checked, include_ticks=False):
    """Report only the proven prefix as complete. Never interpolate a contested group."""
    p = position
    check(symbol == p.symbol, "Foreign tick stream")
    check(type(checked) is bool, "Invalid reference status")
    marks, ordinals, disputes, gaps, ambiguous = [], [], [], [], []
    times = (set(state.groups) | set(state.conflicts) | state.partial | {p.opened, p.closed}
             if state is not None else set())
    for ms in sorted(t for t in times if p.opened <= t <= p.closed):
        rows = state.groups.get(ms, ())
        low = p.open_after if ms == p.opened else 0
        high = p.close_after if ms == p.closed else None
        if ms == p.closed and high == 0:
            continue
        if ms in state.conflicts:
            disputes.append(ms)
            continue
        if ms in state.partial:
            gaps.append(ms)
            # Retain the known ordered prefix for observed extrema only.
        if not state.first <= ms <= state.seen:
            continue
        if any(n is not None and n > len(rows) for n in (low, high)):
            ambiguous.append(ms)
            continue
        if rows and (low is None or ms == p.closed and high is None):
            ambiguous.append(ms)
            continue
        for ordinal, row in enumerate(rows):
            if ordinal < (low or 0) or high is not None and ordinal >= high:
                continue
            bid, ask = map(quote_value, row[1:3])
            marks.append(PriceMark(ms, bid, ask, p.point, int(row[4])))
            ordinals.append(ordinal)

    # A proven close before the first tick of a millisecond needs no data at that stamp.
    through = p.closed - int(p.close_after == 0)
    if state is None:
        reason = "unavailable_stream"
    elif disputes:
        reason = "disputed_ticks"
    elif ambiguous:
        reason = "boundary_order"
    elif gaps:
        reason = "partial_group"
    elif p.opened < state.first or through > state.seen:
        reason = "outside_window"
    elif through > state.confirmed:
        reason = "beyond_frontier"
    elif not checked:
        reason = "pending_reference"
    else:
        reason = None
    result = excursions(marks, p.side, p.entry, covered=reason is None)
    if reason is None and result["price"] is None:
        reason = "invalid_quote" if marks else "no_ticks"
    quality = {None:"complete", "disputed_ticks":"conflict", "partial_group":"partial",
               "invalid_quote":"partial", "no_ticks":"missing"}.get(reason, "unknown")
    for field in ("observed_price", "observed_points", "price", "points"):
        if result[field] is not None:
            for extreme in result[field].values():
                idx = extreme["index"]
                extreme["ordinal"] = None if idx is None else ordinals[idx]
    if include_ticks:
        result["ticks"] = list(zip(marks, ordinals))
    return dict(key=p.key, symbol=p.symbol, side=p.side, quality=quality, reason=reason,
                disputed_ms=disputes, partial_ms=gaps, ambiguous_ms=ambiguous,
                observed_ticks=len(marks), **result)


def portfolio(positions, streams):
    """Rebuild the eligible sample, including withdrawals after late evidence."""
    records = {}
    for p in positions:
        check(p.key not in records, "Duplicate position")
        state, checked = streams.get(p.symbol, (None, False))
        records[p.key] = evaluate(p, p.symbol, state, checked=checked)
    eligible = sorted(k for k, v in records.items() if v["points"] is not None)
    exclusions = Counter(v["reason"] or "no_point" for v in records.values() if v["points"] is None)
    return dict(total=len(records), eligible=eligible, excluded=dict(exclusions), records=records)
