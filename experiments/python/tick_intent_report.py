"""TICKS-13. Synthetic observations, isolated temporary files and our own children."""
from dataclasses import replace
from decimal import Decimal
import json
from multiprocessing import get_context, parent_process
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from stage_report import check
from tick_anchor_store import (PendingUpdate, StaleHead, confirm, evaluate_stored, load,
                               provision, transfer)
from tick_anchors import DifferentBranch
from tick_anchors_report import EDGE, save, source, start
from tick_excursions import Position
from tick_intent import reserve, resume
from tick_recovery import FIRST
from tick_versions import sealed_view

BATCH = (source("4"), source())
CUTS = ("before_ticks", "written_1", "written_2", "updated", "committed")


def child(path, journal, pending, point):
    if parent_process() is None:
        raise RuntimeError("Test child required")

    def cut(stage):
        if stage == point:
            os._exit(87)

    resume(path, journal, pending, BATCH, cut)


def interrupt(path, journal, pending, point):
    proc = get_context("spawn").Process(target=child, args=(path, journal, pending, point))
    proc.start()
    try:
        proc.join(45)
        check(proc.exitcode == 87, "Missed interruption")
    finally:
        if proc.is_alive():
            proc.terminate()
            proc.join()
        proc.close()


def reject(reason, action, *args):
    try:
        action(*args)
    except reason:
        return
    raise AssertionError(f"Expected {reason.__name__}")


def report():
    positions = [Position(k, symbol, "SELL", Decimal(100), Decimal(1), FIRST, end, 0, 0)
                 for k, symbol, end in (("before", "S", EDGE), ("hit", "S", EDGE+1),
                                        ("peer", "T", EDGE+1))]
    advisers = {p.key: "one" for p in positions}
    results = {}
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        peer = start(folder, "peer", replace(source(), symbol="T", role=1))
        peer_store = folder/"peer-proof.sqlite"
        peer_head = provision(peer_store, peer)
        for stage, count in zip(CUTS, (1, 2, 3, 3, 3), strict=True):
            journal = start(folder, stage, source())
            store = folder/(stage+"-proof.sqlite")
            original = save(journal)
            old = provision(store, journal)
            pending = reserve(store, journal, old, BATCH)
            check(save(journal) == original, "Reservation changed journal")
            interrupt(store, journal, pending, stage)
            peer_head = transfer(peer_store, peer_head)

            def sample(status):
                result = evaluate_stored(positions, advisers, {"S": journal, "T": peer},
                                         {"S": store, "T": peer_store})
                s = result["coverage"]["S"]
                check(s.get("error", s["status"]) == status, "Unexpected admission")
                eligible = ["peer"] if status == "PendingUpdate" else ["before", "peer"]
                check(result["eligible"] == eligible and result["coverage"]["T"]["status"] == "verified",
                      "Wrong portfolio selection")
                return result["eligible"]

            recovered = load(store)
            last = source("4") if count == 2 else source()
            _, verdict, _ = sealed_view(*journal[:2], last)
            check(verdict["arrivals"] == count, "Wrong durable prefix")
            result = dict(arrivals=count, pending=recovered.pending is not None)
            if stage == "committed":
                check(recovered.anchor == pending.pending and recovered.pending is None, "Lost commit")
                check(confirm(store, journal, pending) == recovered, "Lost reply retry")
            else:
                check(recovered == pending, "Lost reservation")
                result["during"] = sample("PendingUpdate")
                if stage == "updated":
                    for p, data in zip(journal[:2], original):
                        p.write_bytes(data)
                    reject(PendingUpdate, confirm, store, journal, pending)
                    reject(DifferentBranch, resume, store, journal, pending, (source("2"), source()))
                    check(save(journal) == original and load(store) == pending, "Unexpected change")
                    result["after_rollback"] = sample("PendingUpdate")
                successor = transfer(store, pending)
                unchanged = save(journal)
                reject(StaleHead, resume, store, journal, pending, BATCH)
                check(save(journal) == unchanged and load(store) == successor, "Stale writer changed data")
                recovered = resume(store, journal, successor, BATCH)
                check(recovered.pending is None and recovered.anchor == pending.pending, "Wrong target")
            check(load(store) == recovered, "Wrong stored confirmation")
            result["final"] = sample("conflict")
            results[stage] = result
    return results


if __name__ == "__main__":
    print(json.dumps(report(), indent=2))
