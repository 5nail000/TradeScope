"""Fixed synthetic examples for TEST-EXEC-001 and TEST-POS-001. No terminal access."""
from dataclasses import asdict, replace
from decimal import Decimal as D
import json

from position_replay import Book, Deal, Order, Snapshot, deviation, execution, transitions
from tick_windows import points

B, S, ACCOUNT = "P-B", "P-S", "lab"
ONE = D("1.0")
PART = D("0.4")
REST = D("0.6")
BUY_PRICE, SELL_PRICE = D("100.00"), D("100.40")


def partial_case(cancel=False, reverse=False, *, initial_delay=0, tail_delay=0):
    order = Order(ACCOUNT, "O", "P", "BUY", ONE, 1000, 1090 + initial_delay + tail_delay,
                  "cancelled" if cancel else "filled",
                  cancelled_volume=REST if cancel else D(0))
    fills = [Deal(ACCOUNT, "D1", "O", "P", "BUY", "in", 1020 + initial_delay, PART, BUY_PRICE, 42, "expert")]
    if not cancel:
        fills.append(replace(fills[0], id="D2", ms=1080 + initial_delay + tail_delay,
                             volume=REST, price=D("100.10")))
    return execution(order, fills[::-1] if reverse else fills, reference=BUY_PRICE,
                     quote=(D("99.98"), D("100.00")))


def events(primary=B):
    if primary not in (B, S, None):
        raise ValueError("Invalid Close By side")
    result = [
        Order(ACCOUNT, "OB", B, "BUY", ONE, 80, 110),
        Deal(ACCOUNT, "DB", "OB", B, "BUY", "in", 100, ONE, BUY_PRICE, 42, "expert"),
        Order(ACCOUNT, "OS", S, "SELL", ONE, 130, 160),
        Deal(ACCOUNT, "DS", "OS", S, "SELL", "in", 150, ONE, SELL_PRICE, 42, "expert"),
        Order(ACCOUNT, "OX", B, "SELL", PART, 680, 710),
        Deal(ACCOUNT, "DX", "OX", B, "SELL", "out", 700, PART, D("100.60"), 77, "expert", D("24")),
    ]
    if primary is not None:
        peer = S if primary == B else B
        result.append(Order(ACCOUNT, "OC", primary, "CLOSE_BY", REST, 880, 910, position_by=peer))
        for pos, side, price in ((B, "SELL", SELL_PRICE), (S, "BUY", BUY_PRICE)):
            result.append(Deal(ACCOUNT, "DC-"+pos, "OC", pos, side, "out_by", 900, REST,
                               price, 77, "expert", D("24") if pos == primary else D("0")))
    return result


def snapshots():
    """Independent observed states, relative milliseconds. Closing a side removes its ticket."""
    result = []
    for t, sl, tp in [(210, "99.00", "102.00"), (310, "99.20", "102.00"),
                      (410, "99.40", "102.00"), (510, "99.60", "102.00"),
                      (610, "99.60", "101.80"), (710, "99.60", "101.80"),
                      (810, "99.60", "101.80"), (910, None, None)]:
        buy = Snapshot(ACCOUNT, B, "B2" if t >= 810 else "B1", t, 700 if t >= 710 else 100,
                       REST if t >= 710 else ONE, D(sl) if sl else None, D(tp) if tp else None)
        sell = Snapshot(ACCOUNT, S, "S1", t, 900 if t >= 910 else 150,
                        PART if t >= 910 else ONE, D("101.40"), D("98.80"))
        result.append({x.ticket: x for x in ([buy, sell] if t < 910 else [sell])})
    return result


def hedge_case(primary=B, *, reverse=False, gap=False):
    feed = events(primary)
    book = Book(ACCOUNT, reversed(feed) if reverse else feed)
    states = snapshots()
    if gap:
        states.pop(2)  # Independent indication of missing coverage, no replacement value.
    if primary is None:
        states.pop()
    timeline, changes = [], []
    last = {}
    for by_ticket in states:
        t = next(iter(by_ticket.values())).observed_ms
        at = book.at(t)
        open_by_id = {p: x for p, x in at.items() if x.volume}
        by_id = {snapshot.position: snapshot for snapshot in by_ticket.values()}
        if len(by_ticket) != len(by_id) or set(by_id) != set(open_by_id):
            raise ValueError("Incomplete ticket enumeration")
        for pos, snap in by_id.items():
            if snap.volume != open_by_id[pos].volume:
                raise ValueError("Snapshot and execution volumes disagree")
            if pos in last:
                notice = t-3 if pos == B and t in (310, 410, 510, 610) else None
                change = transitions(last[pos], snap, notice_ms=notice, gap=gap and t == 510)
                if change["endpoint_changes"] or change["coverage"] == "gap":
                    changes.append(change)
        timeline.append(dict(ms=t, positions=[asdict(x) for x in by_ticket.values()],
                             disappeared=sorted(set(last)-set(by_id))))
        last = by_id

    partial = book.at(710)
    final = book.at(910)
    marks = {key: pos.mark(D("100.50"), D("100.52"), D("100"), ONE)
             for key, pos in partial.items()}
    unknown = partial[B].mark(D("100.50"), D("100.52"), D("100"), None)
    ledger = {key: dict(author=pos.author, side=pos.side, remaining=pos.volume,
                        realized=pos.realized, deals=[asdict(d) for d in pos.deals],
                        primary_selection=book.history(key, both_links=False),
                        linked=book.history(key)) for key, pos in final.items()}
    return dict(orders=[asdict(book.orders[k]) for k in sorted(book.orders)],
                snapshot_history=timeline, changes=changes, positions=ledger,
                partial_marks=marks, missing_conversion=unknown,
                realized_total=sum(d.cash for d in book.deals.values()))


def report():
    cases = {}
    for name, primary in [("independent", None), ("buy_first", B), ("sell_first", S)]:
        for missing in (False, True):
            data = hedge_case(primary, gap=missing)
            if data != hedge_case(primary, gap=missing, reverse=True):
                raise AssertionError("Delivery order changed the ledger")
            cases[name+("_gap" if missing else "")] = data
    executions = {}
    for name, options in (("filled", {}), ("cancelled", dict(cancel=True)),
                          ("initial_delay", dict(initial_delay=1000)), ("tail_delay", dict(tail_delay=1000))):
        executions[name] = partial_case(**options)
        if executions[name] != partial_case(reverse=True, **options):
            raise AssertionError("Delivery order changed execution metrics")
    charges = Deal(ACCOUNT, "F", "OF", "PF", "SELL", "out", 100, PART, D("100.60"), 77,
                   "expert", D("24"), D("-2"), D("-1"), D("-0.50"))
    quotes = [(1, "99.75", "99.77"), (2, "100.40", "100.42")]
    observed = points(quotes, True, BUY_PRICE, D("0.01"))
    return dict(synthetic=True, symbol="LAB", currency="USD", time_unit="relative_ms",
                executions=executions,
                hedges=cases, independent_examples=dict(
                    sell_adverse=deviation("SELL", D("99.90"), D("100.00")),
                    posted_net=charges.cash, rejection_count=1, rejection_rate=None,
                    buy_points=observed, buy_with_gap=dict(observed=observed, full=None)))


if __name__ == "__main__":
    print(json.dumps(report(), default=str, indent=2))
