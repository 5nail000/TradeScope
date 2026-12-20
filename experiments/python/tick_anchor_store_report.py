"""TICKS-12. Interrupt only spawned test writers at deterministic barriers."""
from contextlib import contextmanager
from dataclasses import replace
from decimal import Decimal
import json
from multiprocessing import get_context, parent_process
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from stage_report import check
from tick_anchor_store import Head, StaleHead, confirm, evaluate_stored, load, provision, transfer
from tick_anchors import advance_anchor
from tick_anchors_report import EDGE, save, source, start
from tick_excursions import Position
from tick_recovery import FIRST
from tick_versions import observe


def _writer(pipe, store, journal, expected, pause):
    if parent_process() is None:
        raise RuntimeError("Test child required")

    def barrier(stage):
        if stage == pause:
            pipe.send(stage)
            if not pipe.poll(45):
                raise TimeoutError("Parent did not release barrier")
            command = pipe.recv()
            if command == "crash":
                os._exit(86)
            check(command == "resume", "Unknown command")

    try:
        pipe.send(confirm(store, journal, expected, barrier))
    except StaleHead:
        pipe.send("stale")
    finally:
        pipe.close()


def receive(pipe):
    check(pipe.poll(45), "Writer did not reach checkpoint")
    return pipe.recv()


@contextmanager
def worker(store, journal, expected, pause=None):
    ctx = get_context("spawn")
    parent, child = ctx.Pipe()
    proc = ctx.Process(target=_writer, args=(child, store, journal, expected, pause))
    proc.start()
    child.close()
    try:
        if pause:
            check(receive(parent) == pause, "Missed checkpoint")
        yield proc, parent
        proc.join(45)
        check(proc.exitcode == (86 if pause in CRASH_POINTS else 0), "Unexpected writer exit")
    finally:
        parent.close()
        if proc.is_alive():
            proc.terminate()
            proc.join()
        proc.close()


CRASH_POINTS = ("before_update", "updated", "committed")


def rollback_control():
    """Negative control. A rollback of unacknowledged observations can go unnoticed."""
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        journal = start(folder, "local", source())
        original = save(journal)
        store = folder/"proof.sqlite"
        head = provision(store, journal)
        pos = Position("hit", "S", "SELL", Decimal(100), Decimal(1), FIRST, EDGE+1, 0, 0)

        def eligible():
            return evaluate_stored([pos], {"hit": "one"}, {"S": journal}, {"S": store})["eligible"]

        initial = eligible()
        observe(*journal[:2], source("4"))
        observe(*journal)
        with worker(store, journal, head, "updated") as (_, pipe):
            pipe.send("crash")
        pending = eligible()
        for path, data in zip(journal[:2], original):
            path.write_bytes(data)
        returned = eligible()
        check(load(store) == head and (initial, pending, returned) == (["hit"], [], ["hit"]),
              "Unexpected outcome for lost unacknowledged changes")
        return [initial, pending, returned]


def report():
    positions = [Position(k, symbol, "SELL", Decimal(100), Decimal(1), FIRST, end, 0, 0)
                 for k, symbol, end in (("before", "S", EDGE), ("hit", "S", EDGE+1),
                                        ("peer", "T", EDGE+1))]
    advisers = {p.key: "one" for p in positions}
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        local = start(folder, "local", source())
        peer = start(folder, "peer", replace(source(), symbol="T", role=1))
        peer_store = folder/"peer-proof.sqlite"
        peer_head = provision(peer_store, peer)
        paths = {key: folder/(key+".sqlite") for key in (*CRASH_POINTS, "handoff", "race")}
        initial = {k: provision(path, local) for k, path in paths.items()}
        observe(*local[:2], source("4"))
        observe(*local)

        def sample(path, expected):
            result = evaluate_stored(positions, advisers, {"S": local, "T": peer},
                                     {"S": path, "T": peer_store})
            status = result["coverage"]["S"]
            reason = status.get("error", status["status"])
            check(reason == expected, "Wrong recovery status")
            eligible = ["before", "peer"] if expected == "conflict" else ["peer"]
            check(result["eligible"] == eligible and result["coverage"]["T"]["status"] == "verified",
                  "Incorrect eligibility")
            return reason

        cases = {}
        for stage in CRASH_POINTS:
            path, old = paths[stage], initial[stage]
            target = Head(old.generation, advance_anchor(local, old.anchor))
            with worker(path, local, old, stage) as (_, pipe):
                # The other instrument must still be writable while S is paused.
                peer_head = transfer(peer_store, peer_head)
                check(load(peer_store) == peer_head, "Peer did not advance")
                pipe.send("crash")
            committed = stage == "committed"
            recovered = load(path)
            check(recovered == (target if committed else old), "Partial update")
            state = sample(path, "conflict" if committed else "UnconfirmedTail")
            with worker(path, local, old) as (_, pipe):
                check(receive(pipe) == target, "Wrong result after restart")
            check(load(path) == target, "Restart did not preserve the exact version")
            cases[stage] = dict(recovered=recovered.anchor.count, state=state,
                                retry=sample(path, "conflict"), peer_generation=peer_head.generation)

        path, old = paths["handoff"], initial["handoff"]
        with worker(path, local, old, "prepared") as (_, pipe):
            new = transfer(path, old)
            pipe.send("resume")
            check(receive(pipe) == "stale", "Old writer survived handoff")
        check(load(path) == new and new.anchor == old.anchor, "Old writer modified the new generation")
        cases["handoff"] = dict(generation=new.generation, retained=new.anchor.count,
                                state=sample(path, "UnconfirmedTail"))
        confirm(path, local, new)
        cases["handoff"]["retry"] = sample(path, "conflict")

        path, old = paths["race"], initial["race"]
        with worker(path, local, old, "prepared") as (_, pipe):
            observe(*local[:2], source("2"))
            observe(*local)
            newer = confirm(path, local, old)
            pipe.send("resume")
            check(receive(pipe) == "stale", "Stale writer replaced a later confirmation")
        check(load(path) == newer and newer.anchor.count == 5, "Newer head lost")
        cases["race"] = dict(generation=newer.generation, retained=newer.anchor.count,
                             state=sample(path, "conflict"))
        return cases


if __name__ == "__main__":
    print(json.dumps(dict(recovery=report(), rollback=rollback_control()), indent=2))
