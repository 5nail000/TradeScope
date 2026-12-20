"""LAT-04. Synthetic market orders. The history pass has no access to the sender traces."""
from dataclasses import asdict, replace
from decimal import Decimal as D
import json

from fill_latency import History, Revision, Trace, freeze, reveal, summarize
from latency_lab import Boundary
from position_replay import Deal, Order
from stage_report import check


def history(ticket, setup, done, fills, *, cancelled="0", coverage="end"):
    remainder = D(cancelled)
    order = Order("lab", ticket, "p"+ticket, "BUY", D("1"), setup, setup+done,
                  "cancelled" if remainder else "filled", cancelled_volume=remainder)
    revisions = []
    for name, offset, volume in fills:
        deal = Deal("lab", ticket+name, ticket, order.position, order.side, "in",
                    setup+offset, D(volume), D("100"), 0, "synthetic")
        revisions.append(Revision(deal, 1))
    return History(order, "H", tuple(revisions),
                   order.done_ms if coverage == "end" else None if coverage is None else setup+coverage)


def cases():
    adjusted = history("E", 2000, 90, [("1", 2, ".4"), ("2", 80, ".6"), ("3", 45, ".4")])
    old, last, replacement = adjusted.revisions
    removal = replace(old, version=2, state="cancelled")
    return (
        history("A", 10, 1001, [("1", 1000, "1")]),
        history("B", 1010, 6, [("1", 5, "1")]),
        history("C", 10, 1021, [("2", 1020, ".6"), ("1", 20, ".4")]),
        history("D", 1200, 140, [("1", 20, ".2"), ("2", 80, ".3")], cancelled=".5"),
        replace(adjusted, revisions=(removal, last, old, replacement, last)),
        history("F", 2400, 18, [], cancelled="1"),
        history("G", 2600, 90, [("1", 20, ".4"), ("2", 80, ".6")], coverage=25),
        history("H", 2800, 1, [("1", 0, ".4"), ("2", 0, ".6")]),
        history("I", 3000, 10, [("1", -1, "1")]),
        replace(history("J", 3100, 50, [("1", 20, "1")]), kind="pending"),
    )


def trace(ticket, mode, call_us, reply_us):
    start = Boundary("lab", ticket, "initiator", "one", 400000, "r"+ticket, 0)
    return Trace("lab", ticket, start.origin, start.session, start.request, mode, start,
                 replace(start, us=start.us+call_us), replace(start, us=start.us+reply_us))


def controls():
    return (trace("A", "sync", 1019000, 1020000), trace("B", "async", 150, 1025000),
            trace("C", "async", 120, 40000), trace("D", "sync", 35000, 38000),
            trace("E", "async", 140, 99000), trace("F", "sync", 28000, 30000),
            trace("G", "async", 160, 95000), trace("H", "sync", 11000, 15000))


def report():
    frozen = freeze(cases())
    check(frozen == freeze(replace(h, revisions=tuple(reversed(h.revisions))) for h in reversed(cases())),
          "Arrival order influenced the intervals")
    blind = reveal(frozen, ())
    check(all(r["call_ms"] is None and r["reply_ms"] is None for r in blind), "Clock leak")
    expected = {"A": (1000, 1000, None, 1001), "B": (5, 5, None, 6),
                "C": (20, 1020, 1000, 1021), "D": (20, None, 60, 140),
                "E": (45, 80, 35, 90), "F": (None, None, None, 18),
                "G": (20, None, None, 90), "H": (0, 0, 0, 1)}
    by_key = {f.ticket: f for f in frozen}
    for key, wanted in expected.items():
        h = by_key[key]
        check((h.first_ms, h.full_ms, h.span_ms, h.done_ms) == wanted, "Wrong history interval")
    check(by_key["E"].withdrawn == ("E1",) and by_key["I"].quality == "conflict" and
          by_key["J"].quality == "not_market", "Wrong exclusions")
    rows = reveal(frozen, controls())
    check(tuple(r["history"] for r in rows) == frozen, "Sender changed the history")
    # Oracle only. Artificial timeline C is specified on a single simulation clock.
    oracle = dict(submitted=0, registered=10, first=30, reply=40, last=1030, done=1031)
    c = next(r for r in rows if r["history"].ticket == "C")
    check(c["reply_ms"] == oracle["reply"]-oracle["submitted"] and
          c["history"].full_ms == oracle["last"]-oracle["registered"] and
          oracle["first"] < oracle["reply"] < oracle["last"], "Wrong early-response control")
    return dict(synthetic=True, blind_sender_count=0, early_reply_fixture=oracle,
                orders=[dict(asdict(r["history"]), mode=r["mode"], call_ms=r["call_ms"],
                             reply_ms=r["reply_ms"]) for r in rows],
                summary={mode: summarize(rows, mode) for mode in ("sync", "async")})


if __name__ == "__main__":
    print(json.dumps(report(), indent=2))
