"""LAT-04. Market history snapshots and separately bound synthetic sender traces."""
from dataclasses import dataclass
from decimal import Decimal
from statistics import median

from latency_lab import Boundary, interval
from position_replay import Deal, Order, execution
from stage_report import check


@dataclass(frozen=True)
class Revision:
    deal: Deal
    version: int
    state: str = "active"
    clock: str = "H"


@dataclass(frozen=True)
class History:
    order: Order
    clock: str
    revisions: tuple
    # Inclusive end of independently proven continuous coverage from setup.
    covered_until: int | None
    kind: str = "market"


@dataclass(frozen=True)
class Frozen:
    account: str
    ticket: str
    outcome: str
    quality: str
    first_ms: int | None = None
    full_ms: int | None = None
    span_ms: int | None = None
    done_ms: int | None = None
    active: tuple = ()
    withdrawn: tuple = ()


def effective(history):
    """Revision ranks are explicit fixture evidence. Arrival order has no authority."""
    versions, latest = {}, {}
    o = history.order
    for change in history.revisions:
        d = change.deal
        check(d.id and change.clock == history.clock and (d.account, d.order, d.position, d.side) ==
              (o.account, o.id, o.position, o.side), "Foreign deal")
        check(type(change.version) is int and change.version >= 0 and
              change.state in ("active", "cancelled", "deleted"), "Unknown revision")
        key = d.id, change.version
        check(versions.setdefault(key, change) == change, "Conflicting revision")
        if d.id not in latest or latest[d.id].version < change.version:
            latest[d.id] = change
    active = [r.deal for r in latest.values() if r.state == "active"]
    withdrawn = sorted(k for k, r in latest.items() if r.state != "active")
    return active, tuple(withdrawn)


def freeze_order(history):
    """No sender marks, mode, journal values, network or arrival clocks in this API."""
    o = history.order
    key = o.account, o.id, o.status
    if history.kind != "market":
        return Frozen(*key, "not_market")
    try:
        until = history.covered_until
        check(o.account and o.id and o.position and history.clock and type(o.setup_ms) is int and
              type(o.done_ms) is int and (until is None or
              (type(until) is int and o.setup_ms <= until <= o.done_ms)), "Invalid coverage")
        active, withdrawn = effective(history)
        check(all(type(d.ms) is int for d in active), "Invalid server time")
        check(all(type(v) is Decimal and v.is_finite() for v in
                  (o.volume, o.cancelled_volume, *(d.volume for d in active))), "Invalid volume")
        result = execution(o, active)
    except ValueError:
        return Frozen(*key, "conflict")
    complete = until == o.done_ms and not result["unaccounted"]
    first = result["first_ms"]
    if first is not None and (until is None or o.setup_ms+first > until):
        first = None
    return Frozen(*key, "complete" if complete else "incomplete", first,
                  result["full_ms"] if complete and o.status == "filled" else None,
                  result["span_ms"] if complete else None, result["done_ms"],
                  tuple(row[0] for row in result["fills"]), withdrawn)


def freeze(histories):
    orders = {}
    owners = {}
    for h in histories:
        key = h.order.account, h.order.id
        check(key not in orders, "Duplicate order snapshot")
        for change in h.revisions:
            deal = change.deal
            check(owners.setdefault((deal.account, deal.id), key) == key,
                  "Deal claimed by two orders")
        orders[key] = freeze_order(h)
    return tuple(orders[k] for k in sorted(orders))


@dataclass(frozen=True)
class Trace:
    account: str
    ticket: str
    sender: str
    session: str
    request: str
    mode: str
    start: Boundary
    returned: Boundary
    reply: Boundary


def reveal(frozen, traces):
    """Join independently proven requests. The precomputed history is immutable."""
    index, identities = {}, set()
    for trace in traces:
        key = trace.account, trace.ticket
        identity = trace.account, trace.sender, trace.session, trace.request
        check(key not in index and identity not in identities and all(identity) and
              trace.mode in ("sync", "async") and trace.sender != "broker", "Ambiguous request")
        for mark in (trace.start, trace.returned, trace.reply):
            check((mark.account, mark.order, mark.origin, mark.session, mark.request) ==
                  (*key, trace.sender, trace.session, trace.request), "Unbound sender mark")
        check(trace.start.us <= trace.returned.us <= trace.reply.us, "Invalid sender sequence")
        index[key] = trace
        identities.add(identity)
    result = []
    for order in frozen:
        trace = index.pop((order.account, order.ticket), None)
        row = dict(history=order, mode=None, call_ms=None, reply_ms=None,
                   before_registration_ms=None, broker_cause=None)
        if trace is not None:
            row["mode"] = trace.mode
            for name, end in (("call_ms", trace.returned), ("reply_ms", trace.reply)):
                measured = interval(trace.start, end, origin=trace.sender, request=trace.request)
                row[name] = measured["ms"]
        result.append(row)
    check(not index, "Unknown order for trace")
    return result


def summarize(rows, mode):
    selected = [r for r in rows if r["mode"] == mode and
                r["history"].quality in ("complete", "incomplete")]
    fields = ("first_ms", "full_ms", "span_ms", "done_ms")
    counts = {name: sum(getattr(r["history"], name) is not None for r in selected)
              for name in fields}
    comparisons = {}
    for clock in ("call_ms", "reply_ms"):
        for field in ("first_ms", "full_ms"):
            gaps = [abs(r[clock]-getattr(r["history"], field)) for r in selected
                    if r[clock] is not None and getattr(r["history"], field) is not None]
            comparisons[clock+"_"+field] = dict(n=len(gaps), median=median(gaps) if gaps else None,
                                                low=min(gaps, default=None), high=max(gaps, default=None))
    return dict(n=len(selected), available=counts, differences=comparisons)
