"""LAT-07. One linked OTC stop and one ordered, integer-price tick stream."""
from bisect import bisect_left
from dataclasses import dataclass

from latency_lab import Quote, stop_delay
from tick_windows import TickWindow, digest


@dataclass(frozen=True)
class Cut:
    """Independent evidence of how many ticks at this ms precede the event."""
    count: int
    group_hash: str


@dataclass(frozen=True)
class Level:
    revision: int
    ms: int
    price: int
    cut: Cut | None = None


@dataclass(frozen=True)
class Stop:
    kind: str
    placed: int
    first_fill: int
    levels: tuple[Level, ...]
    source: str
    fill_price: int
    fill_cut: Cut | None = None


def boundary(group, cut):
    if cut is None:
        return None if group else 0
    if (type(cut.count) is not int or not 0 <= cut.count <= len(group)
            or cut.group_hash != digest(group)):
        return None
    return cut.count


def reconstruct(order: Stop, history: TickWindow, *, source, rule_known,
                versions_complete, coverage_verified, linked_same_clock):
    """Inputs attest linkage and coverage independently of snapshot equality."""
    result = dict(state=None, observed_ms=None, trigger_quote_ms=None, jump=None,
                  broker_activation_ms=None, source=source, price=None, level=None,
                  revision=None, first_fill=order.first_fill, fill_price=order.fill_price)

    def rejected(reason):
        return dict(result, state=reason)

    if order.kind not in ("BUY_STOP", "SELL_STOP") or not rule_known:
        return rejected("unsupported")
    if not linked_same_clock or not source or source != order.source:
        return rejected("unlinked")
    start, end = order.placed, order.first_fill
    levels = order.levels
    if type(start) is not int or type(end) is not int or end <= start:
        return rejected("invalid_interval")
    if (not versions_complete or not levels or levels[0].ms != start or any(
            type(level.ms) is not int or level.revision != i
            or type(level.price) is not int or level.price <= 0
            or level.ms >= end for i, level in enumerate(levels, 1))):
        return rejected("unknown_level")
    if any(a.ms >= b.ms for a, b in zip(levels, levels[1:])):
        return rejected("ambiguous_revision")
    result.update(level=levels[-1].price, revision=levels[-1].revision)
    if any(start <= ms <= end for ms in history.conflicts):
        return rejected("disputed_history")
    if not coverage_verified or history.first > start or history.confirmed < end:
        return rejected("gap")

    # Cut the ordered tape into half-open segments before evaluating any price.
    tape = []
    for ms in sorted(t for t in history.groups if start <= t <= end):
        tape.extend(history.groups[ms])
    times = [r[0] for r in tape]
    edges = []
    for ms, cut in [(v.ms, v.cut) for v in levels] + [(end, order.fill_cut)]:
        n = boundary(history.groups.get(ms, ()), cut)
        if n is None:
            return rejected("ambiguous_boundary")
        edges.append(bisect_left(times, ms) + n)
    for i, level in enumerate(levels):
        result.update(level=level.price, revision=level.revision, price=None)
        segment = tape[edges[i]:edges[i+1]]
        if any(len(r) < 3 or type(r[1]) is not int or type(r[2]) is not int
               or not 0 < r[1] <= r[2] for r in segment):
            return rejected("invalid_quote")
        quotes = [Quote(*r[:3]) for r in segment]
        event = stop_delay(order.kind, level.price, level.ms, end, quotes)
        if event["state"] == "no_crossing":
            continue
        buy = order.kind == "BUY_STOP"
        result["price"] = next(q.ask if buy else q.bid for q in quotes
                               if (q.ask >= level.price if buy else q.bid <= level.price))
        if event["state"] != "estimated":
            return rejected(event["state"])
        if i + 1 < len(levels):
            return rejected("revision_after_crossing")
        return dict(result, **event)
    return rejected("no_crossing")
