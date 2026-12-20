"""BURST-02. Real exits only in spawned children with synthetic throwaway queues."""
import json
from multiprocessing import get_context, parent_process
import os
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from burst import Ledger, MODES, SIZES, distort, fixture, replay
from burst_store import audit, database, deliver, pending, provision, unpack
from stage_report import check

FAULTS = {"before":71, "after":72, "ack":73}


def interrupted(folder, manifest, number, fault):
    check(parent_process() is not None, "A child process is required")
    def stop(stage):
        if stage == fault:
            os._exit(FAULTS[stage])
    with database(folder/"queue.sqlite") as queue, database(folder/"inbox.sqlite") as inbox:
        for index, raw in pending(queue, manifest):
            deliver(queue, inbox, manifest, index, raw, stop if index == number else None)
    raise AssertionError("Missing interruption")


def crash(folder, manifest, number, fault):
    check(fault in FAULTS and 1 <= number <= manifest.count, "Invalid crash site")
    proc = get_context("spawn").Process(target=interrupted, args=(folder, manifest, number, fault))
    proc.start()
    try:
        proc.join(45)
        check(proc.exitcode == FAULTS[fault], "Child missed crash site")
    finally:
        if proc.is_alive():
            proc.terminate()
            proc.join(5)
        proc.close()


def reconcile(control, received, expected):
    ledger = Ledger("synthetic")
    for event in received:
        ledger.observe("synthetic", "A", event)
    ordered = ledger.ordered("A", len(control))
    gaps = [i for i, fact in enumerate(ordered, 1) if fact is None]
    missing = set(expected["missing_ids"])
    check(gaps == expected["missing_ids"] and
          ordered == [None if e.seq in missing else e.fact for e in control],
          "Durable observations differ from BURST-01")
    stop_gaps = [n for n in gaps if control[n-1].fact.kind == "sl"]
    check(len(stop_gaps) == expected["missing_sl"], "Wrong missing SL count")
    links, partial = ledger.balance()
    check(links == expected["links_before"] and sum(partial.values()) == expected["partial_cents"],
          "Unexpected balance before history")
    history = [e.fact for e in reversed(control) if e.fact.kind != "sl"]
    start = perf_counter_ns()
    added = ledger.reconcile("synthetic", history)
    linked, pnl = ledger.balance()
    elapsed = (perf_counter_ns()-start)/1000
    check(added == expected["added"] and linked == expected["links_after"]
          and pnl == {n+1:(1190,-710,390,-210)[n%4] for n in range(len(control)//8)}
          and sum(pnl.values()) == expected["net_cents"], "Money or history mismatch")
    check(not ledger.reconcile("synthetic", reversed(history))
          and ledger.balance() == (linked, pnl) and ledger.ordered("A", len(control)) == ordered,
          "History doubled money or concealed an observation gap")
    return dict(missing=len(gaps), missing_sl=len(stop_gaps), added=sum(added.values()),
                partial_cents=sum(partial.values()), net_cents=sum(pnl.values()),
                linked=linked, reconciliation_us=elapsed)


def run(size, mode, fault, capacity=None):
    control = fixture(size)
    arrivals = list(distort(control, mode))[:capacity]
    expected = replay(size, mode, capacity=capacity, repeats=1)
    check(len(arrivals) == expected["peak"], "Wrong peak")
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        session = f"synthetic-{size}-{mode}-{capacity}-{fault}"
        manifest = provision(folder, session, size, arrivals)
        del arrivals
        # Interrupt a packet containing a monetary operation, leaving a suffix if possible.
        with database(folder/"queue.sqlite") as queue:
            initial = pending(queue, manifest)
            fills = [i for i, raw in initial if any(e["fact"]["kind"].endswith("_fill")
                     for e in unpack(manifest, i, raw)["events"])]
            number = fills[-2] if len(fills) >= 2 else fills[-1]
        crash(folder, manifest, number, fault)
        with database(folder/"queue.sqlite") as queue, database(folder/"inbox.sqlite") as inbox:
            tail = pending(queue, manifest)
            check(tail == initial[number-1:], "Unacknowledged bytes lost or prefix repeated")
            committed = number - int(fault == "before")
            audit(inbox, manifest, initial[:committed])
            for i, raw in tail:
                deliver(queue, inbox, manifest, i, raw)
        # Reopen both stores. Reconstruct money only from persisted rows, never from ACKs.
        with database(folder/"queue.sqlite") as queue, database(folder/"inbox.sqlite") as inbox:
            check(not pending(queue, manifest), "Undelivered tail")
            received = audit(inbox, manifest, initial)
            check(len(received) == expected["unique"], "Duplicate observation")
        result = reconcile(control, received, expected)
        return dict(size=size, mode=mode, capacity=capacity, fault=fault,
                    peak=manifest.peak, packets=manifest.count, interrupted=number,
                    committed=committed, pending=len(tail), unique=len(received), **result)


def matrix():
    cases = [(n, mode, None) for n in SIZES for mode in MODES]
    cases += [(2048, "clean", 1024), (2048, "mixed", 2048)]
    results = []
    for size, mode, capacity in cases:
        variants = [run(size, mode, fault, capacity) for fault in FAULTS]
        def comparable(result):
            return {k:v for k,v in result.items() if k not in ("fault", "committed", "reconciliation_us")}
        check(all(comparable(v) == comparable(variants[0]) for v in variants),
              "Crash point changed recovered outcome")
        results.append(dict(**comparable(variants[0]),
                            committed=[v["committed"] for v in variants],
                            reconciliation_us=[v["reconciliation_us"] for v in variants]))
    times = [t for r in results for t in r["reconciliation_us"]]
    return dict(synthetic=True, faults=list(FAULTS), trials=len(times),
                median_us=median(times), max_us=max(times), cases=results)


if __name__ == "__main__":
    print(json.dumps(matrix(), indent=2))
