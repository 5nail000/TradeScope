"""TICKS-23. The process holding the leader lock dies during retirement."""
from contextlib import contextmanager, ExitStack
from dataclasses import replace
import json
from multiprocessing import get_context, parent_process
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from fence_restart import acquire, busy, initialize, locked, submit
from stage_report import check
from tick_anchor_store import load
from tick_deferred_profile import hashes
from tick_dual_stall import SCOPE, label, participant, prepare
from tick_handoff import commit_handoff
from tick_handoff_report import inspect
from tick_package_profile import clone, verify
from tick_stall import CRASH, join_writer, partial, receive
from tick_takeover import recheck, takeover

CUTS = ("before_commit", "after_commit")
EXIT = 91


def dispatcher(folder, point, pipe):
    if parent_process() is None:
        raise RuntimeError("Test child required")

    def cut(stage):
        if stage == point:
            os._exit(EXIT)

    with locked(folder, "leader", SCOPE) as leader:
        check(leader is not None, "Missing primary")
        pipe.send("primary")
        grant, proof, head = receive(pipe)
        commit_handoff(folder, grant, proof, head, cut)
        raise AssertionError("Missed interruption")


@contextmanager
def primary(folder, point):
    ctx = get_context("spawn")
    parent, child = ctx.Pipe()
    proc = ctx.Process(target=dispatcher, args=(folder, point, child))
    proc.start()
    child.close()
    try:
        check(receive(parent) == "primary", "Primary did not start")
        with locked(folder, "leader", SCOPE) as guard:
            check(guard is None, "Primary not holding lock")
        yield proc, parent
    finally:
        parent.close()
        if proc.is_alive():
            proc.terminate()
            proc.join()
        proc.close()


def scenario(folder, templates, failed, point):
    check(failed in (0, 1) and point in CUTS and len(templates) >= 3, "Bad fixture")
    survivor = 1-failed
    folder.mkdir()
    queue = folder/"queue"
    queue.mkdir()
    initialize(queue, SCOPE)
    jobs = [clone(t[0], folder/str(i)) for i, t in enumerate(templates)]
    sources = [t[2][0] for t in templates]
    heads = [load(j[2]) for j in jobs]
    committed = point == "after_commit"
    with ExitStack() as stack:
        leader, channel = stack.enter_context(primary(queue, point))
        owners = []
        for i in (0, 1):
            child = stack.enter_context(participant(queue, jobs[i], sources[i], True))
            owners.append(child)
            proc, pipe, grant = child
            pipe.send("write")
            check(grant.slot == i and receive(pipe) == "held" and proc.is_alive(), "Barrier missed")
        dead, command, stale = owners[failed]
        alive, other, peer = owners[survivor]
        proof = jobs[failed][2]
        saved = hashes(jobs[survivor])
        command.send("crash")
        join_writer(dead, CRASH)
        channel.send((stale, proof, heads[failed]))
        join_writer(leader, EXIT)
        before = inspect(queue, stale, proof, heads[failed], committed)
        with takeover(queue, stale, peer, proof, heads[failed]) as (new, outcome):
            check(outcome == ("replayed" if committed else "applied"), "Wrong recovery path")
            heads[failed] = replace(heads[failed], generation=2)
            check(new.epoch == 2 and load(proof) == heads[failed], "Repeated handoff")
            check(not submit(queue, stale) and not submit(queue, peer), "Old publication")
            partial(jobs[failed], templates[failed][2][1], heads[failed])
            with locked(queue, "state", SCOPE) as db:
                check(db.execute("SELECT * FROM epoch ORDER BY g").fetchall() == [(1, 0), (2, 1)]
                      and not db.execute("SELECT * FROM ready").fetchall(), "Lost gap")
            try:
                with acquire(queue, SCOPE, 2, peer.symbol):
                    raise AssertionError("Busy peer admitted")
            except ValueError as exc:
                if "Old symbol still in use" not in str(exc):
                    raise
            for i in [2, failed, *range(3, len(jobs))]:
                fresh = recheck(new, jobs[i], sources[i], heads[i])
                check(fresh.slot == failed and alive.is_alive()
                      and busy(queue, SCOPE) == tuple(s == survivor for s in (0, 1))
                      and hashes(jobs[survivor]) == saved, "Peer disturbed")
            other.send("resume_stale")
            check(receive(other) == "rejected", "Late submission accepted")
            join_writer(alive, 0)
            check(not new.accept(peer.slot, peer.symbol), "Late result accepted")
            with locked(queue, "state", SCOPE) as db:
                check(db.execute("SELECT COUNT(*) FROM ready").fetchone() == (len(jobs)-1,)
                      and not db.execute("SELECT 1 FROM ready WHERE symbol=?", (peer.symbol,)).fetchone(),
                      "Late readiness")
            recheck(new, jobs[survivor], sources[survivor], heads[survivor], completed=True)
            with locked(queue, "state", SCOPE) as db:
                ready = db.execute("SELECT g,symbol FROM ready ORDER BY symbol").fetchall()
                check(ready == sorted((2, label(src.symbol, h)) for src, h in zip(sources, heads, strict=True)),
                      "Wrong readiness")
                check(db.execute("SELECT * FROM work").fetchall() == [(1, survivor, peer.symbol, 0)]
                      and db.execute("SELECT g,slot,symbol FROM handoffs").fetchall()
                      == [(1, failed, stale.symbol)], "Wrong retirement history")
            check(busy(queue, SCOPE) == (False, False), "Leaked lock")
    for i, files in enumerate(jobs):
        verify(files, 3, templates[i][1], sources=templates[i][2])
        check(load(files[2]).generation == heads[i].generation, "Unexpected journal generation")
    return dict(slot=failed, point=point, before=before, outcome=outcome, epoch=new.epoch,
                generations=[h.generation for h in heads[:2]], late="rejected", ready=len(ready))


def report(count=10):
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        templates = prepare(root, count)
        return [scenario(root/f"{i}-{point}", templates, i, point)
                for i in (0, 1) for point in CUTS]


if __name__ == "__main__":
    print(json.dumps(report(), indent=2))
