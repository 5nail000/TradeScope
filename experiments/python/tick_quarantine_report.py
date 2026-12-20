"""TICKS-24. A damaged history must not occupy the last usable slot."""
from contextlib import closing, ExitStack
from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from fence_restart import Grant, Quarantined, acquire, busy, initialize, locked, submit
from stage_report import check
from tick_anchor_store import load
from tick_deferred_profile import hashes
from tick_dual_stall import SCOPE, label, participant, prepare
from tick_package import recover, unpack
from tick_package_profile import clone, verify
from tick_quarantine import isolate
from tick_recovery import connect
from tick_stall import CRASH, join_writer, receive
from tick_takeover import recheck, takeover


class LostReply(Exception):
    pass


def drop_reply(stage):
    if stage == "after_commit":
        raise LostReply()


def corrupt(files):
    with closing(connect(files[0])) as db, db:
        changed = db.execute("UPDATE arrivals SET body=(SELECT body FROM arrivals WHERE n=1) WHERE n=2")
        check(changed.rowcount == 1, "Missing test arrival")


def scenario(folder, templates, failed):
    check(len(templates) >= 3 and failed in (0, 1), "Invalid fixture")
    survivor = 1-failed
    folder.mkdir()
    queue = folder/"queue"
    queue.mkdir()
    initialize(queue, SCOPE)
    jobs = [clone(t[0], folder/str(i)) for i, t in enumerate(templates)]
    sources = [t[2][0] for t in templates]
    heads = [load(j[2]) for j in jobs]
    with ExitStack() as stack:
        owners = []
        for i in (0, 1):
            child = stack.enter_context(participant(queue, jobs[i], sources[i], True))
            owners.append(child)
            proc, pipe, grant = child
            pipe.send("write")
            check(grant.slot == i and receive(pipe) == "held" and proc.is_alive(), "Barrier missed")
        dead, command, stale = owners[failed]
        alive, other, peer = owners[survivor]
        saved = hashes(jobs[survivor])
        command.send("crash")
        join_writer(dead, CRASH)
        files, src = jobs[failed], sources[failed]
        with takeover(queue, stale, peer, files[2], heads[failed]) as (new, outcome):
            check(outcome == "applied", "Handoff failed")
            target = replace(heads[failed], generation=2)
            check(load(files[2]) == target, "Wrong stream")
            check(recover(*files, defer_verdict=True) == "recovered", "Failed to prepare completion")
            verify(files, 3, templates[failed][1], sources=templates[failed][2])
            corrupt(files)
            damaged = hashes(files)
            bad = Grant(SCOPE, new.epoch, failed, label(src.symbol, target))
            try:
                recheck(new, files, src, target, completed=True, hook=drop_reply)
            except LostReply:
                pass
            else:
                raise AssertionError("Lost reply not exercised")
            check(not submit(queue, bad) and not new.accept(failed, bad.symbol), "False readiness")
            try:
                with acquire(queue, SCOPE, new.epoch, bad.symbol):
                    raise AssertionError("Quarantine bypassed")
            except Quarantined:
                pass
            # The first queued instrument is already holding the same slot during retry.
            with acquire(queue, SCOPE, new.epoch, label(sources[2].symbol, heads[2])) as fresh:
                check(fresh and fresh.slot == failed, "Vacancy lost")
                state = (queue/"state.sqlite", *files)
                before = hashes(state)
                check(isolate(new, bad, files, src, target, 2) == "replayed"
                      and hashes(state) == before, "Retry changed files")
                check(recover(*jobs[2], defer_verdict=True) == "recovered"
                      and load(jobs[2][2]) == replace(heads[2], anchor=heads[2].pending, pending=None)
                      and submit(queue, fresh), "New owner displaced")
            check(new.accept(fresh.slot, fresh.symbol), "Replacement lost")
            for i in range(3, len(jobs)):
                grant = recheck(new, jobs[i], sources[i], heads[i])
                check(grant.slot == failed, "Occupied peer slot reused")
            check(alive.is_alive() and hashes(jobs[survivor]) == saved
                  and busy(queue, SCOPE) == tuple(s == survivor for s in (0, 1)), "Peer disturbed")
            with locked(queue, "state", SCOPE) as db:
                check(db.execute("SELECT COUNT(*) FROM ready").fetchone() == (len(jobs)-2,),
                      "Wrong progress before peer return")
            other.send("resume_stale")
            check(receive(other) == "rejected", "Late result accepted")
            join_writer(alive, 0)
            recheck(new, jobs[survivor], sources[survivor], heads[survivor], completed=True)
            with locked(queue, "state", SCOPE) as db:
                ready = db.execute("SELECT g,symbol FROM ready ORDER BY symbol").fetchall()
                check(ready == sorted((2, label(src_i.symbol, heads[i]))
                                      for i, src_i in enumerate(sources) if i != failed), "Wrong readiness")
                check(db.execute("SELECT * FROM work").fetchall() == [(1, survivor, peer.symbol, 0)],
                      "Incorrect remaining assignments")
                check(db.execute("SELECT * FROM quarantine").fetchall() ==
                      [(bad.symbol, 2, failed, target.pending.binding, target.pending.seal,
                        "changed_arrival", 2)], "Wrong quarantine record")
            check(busy(queue, SCOPE) == (False, False), "Slot leaked")
    check(hashes(files) == damaged, "Damaged evidence modified")
    with closing(connect(files[2])) as db:
        _, count, batch = unpack(db.execute("SELECT body FROM package WHERE id=1").fetchone()[0])
        check(count == 1 and batch == tuple(reversed(templates[failed][2])), "Original packet lost")
    for i, job in enumerate(jobs):
        if i != failed:
            verify(job, 3, templates[i][1], sources=templates[i][2])
    return dict(slot=failed, before_return=len(jobs)-2, ready=len(ready), isolated=bad.symbol,
                reason="changed_arrival", arrival=2, retry="replayed", packet="intact")


def report(count=10):
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        templates = prepare(root, count)
        return [scenario(root/f"slot-{i}", templates, i) for i in (0, 1)]


if __name__ == "__main__":
    print(json.dumps(report(), indent=2))
