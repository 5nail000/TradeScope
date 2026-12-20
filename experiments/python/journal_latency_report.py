"""LAT-03. Deterministic blind linkage exercise. All messages and intervals are synthetic."""
from collections import Counter
from decimal import Decimal
import json

from journal_latency import Scope, Request, Action, Page, Reference, freeze, compare
from stage_report import check


SCOPE = Scope("demo", "run", "local", "fixture", "en", "UTC")


def observed():
    def request(key, mode, action, ticket, side="buy", symbol="EURUSD", volume="0.10"):
        return Request(key, SCOPE, mode, Action(action, ticket, symbol, side, Decimal(volume)))

    controls = (
        request("M1", "sync", "market", "101"),
        request("M2", "async", "market", "102"),
        request("M3", "async", "market", "103", "sell"),
        request("M4", "sync", "market", "104"),
        request("M5", "sync", "market", "105"),
        request("M6", "sync", "market", "106", symbol="USDJPY"),
        request("P", "sync", "place", "201"),
        request("U", "async", "modify", "201"),
        request("C", "async", "cancel", "201"),
        request("U1", "sync", "modify", "202"),
        request("U2", "async", "modify", "202"),
        request("C2", "sync", "cancel", "203"),
        request("T", "sync", "activate", "204", "sell"),
        request("R", "async", "reject", None),
        request("U3", "sync", "modify", "205"),
        request("U4", "sync", "modify", "205", volume="0.20"),
    )
    lines = (
        "market #101 buy EURUSD 0.10 done in 5.000 ms",
        "market #102 buy EURUSD 0.10 done in 1005.000 ms",
        "market #103 sell EURUSD 0.10 done in 8.00 ms",
        "market #104 sell EURUSD 0.10 done in 2 ms",
        "market #105 buy EURUSD 0.10 done in 50",
        "market - buy USDJPY 0.10 done in 7 ms",
        "place #201 buy EURUSD 0.10 done in 10 ms",
        "modify #201 buy EURUSD 0.10 done in 14,50 ms",
        "cancel #201 buy EURUSD 0.10 done in 12.001 ms",
        "modify #202 buy EURUSD 0.10 done in 31 ms",
        "modify #202 buy EURUSD 0.10 done in 1031 ms",
        "cancel #203 buy EURUSD 0.10 done in 6 ms",
        "cancel #203 buy EURUSD 0.10 done in 6 ms",
        "activate #204 sell EURUSD 0.10 done in 9 ms",
        "reject - buy EURUSD 0.10 done in 4 ms",
        "modify #205 buy EURUSD 0.20 done in 51 ms",
        "modify #205 buy EURUSD 0.10 done in 7 ms",
    )
    rows = tuple(("Trades", s) for s in lines) + (
        ("Experts", "market #104 buy EURUSD 0.10 done in 2 ms"),)
    # Positions 7 and 8 are overlaps. The second page is imported twice.
    pages = (Page(SCOPE, 1, rows[:8]), Page(SCOPE, 7, rows[6:]), Page(SCOPE, 7, rows[6:]))
    return controls, pages


def reveal():
    # Preassigned synthetic uncertainty, microseconds for the initiator and ms for H.
    # These are independent fixture intervals, not a way to reconstruct missing times.
    times = (("M1", 5000, 9000, 5, 100), ("M2", 150, 1005000, 5, 100),
             ("M3", 110, 8000, 3, None), ("M4", 2000, 2100, 1, 100),
             ("M5", 50000, 50100, 3, 100), ("M6", 7000, 7500, 2, 100),
             ("P", 10900, 13000, None, 100), ("U", 180, 14500, None, 100),
             ("C", 100, 12102, None, 100), ("U1", 31000, 31500, None, 100),
             ("U2", 200, 1031000, None, 100), ("C2", 6000, 6500, None, 100),
             ("T", 2100, 9500, None, 100), ("R", 200, 4000, None, 100),
             ("U3", 7000, 7900, None, 100), ("U4", 47000, 52000, None, 100))
    return tuple(Reference(SCOPE, k, call, reply, first, error,
                           1 if first is not None and error is not None else None)
                 for k, call, reply, first, error in times)


def report():
    requests, pages = observed()
    frozen = freeze(SCOPE, requests, pages, first=1, last=18)
    check(freeze(SCOPE, requests, reversed(pages), first=1, last=18) == frozen, "Page order leak")
    # Only now open the answer key and clocks.
    truth = {"M1": 1, "M2": 2, "M3": 3, "P": 7, "U": 8, "C": 9, "U3": 17, "U4": 16}
    matches = {d.request.key: d.candidates[0] for d in frozen.decisions if d.status == "linked"}
    check(matches == truth, "Incorrect attachment")
    differences = compare(frozen, reveal())
    counts = Counter(d.status for d in frozen.decisions)
    check(counts == dict(linked=8, missing=1, invalid_duration=1, no_ticket=1,
                         unsupported=2, ambiguous=3), "Unexpected coverage")
    summary = {}
    for kind in sorted({r.action.kind for r in requests}):
        rows = [d for d in frozen.decisions if d.request.action.kind == kind]
        summary[kind] = dict(requests=len(rows), lines=sum(a.kind == kind for _, a, _ in frozen.rows),
                             linked=sum(d.status == "linked" for d in rows))
    comparisons = {}
    for mode in ("sync", "async"):
        keys = [r.key for r in requests if r.mode == mode and r.key in matches]
        comparisons[mode] = {}
        for boundary in ("call", "reply", "first"):
            values = [differences[k][boundary] for k in keys if boundary in differences[k]]
            comparisons[mode][boundary] = dict(within=sum(v["within"] is True for v in values),
                                               outside=sum(v["within"] is False for v in values),
                                               unknown=sum(v["within"] is None for v in values))
    return dict(synthetic=True, requests=len(requests), unique_rows=len(frozen.rows),
                repeated_rows=frozen.repeats, ignored=frozen.ignored, unlinked=frozen.unlinked,
                counts=dict(counts), classes=summary, by_mode=comparisons, differences=differences)


if __name__ == "__main__":
    print(json.dumps(report(), indent=2, default=str))
