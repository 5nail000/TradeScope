"""TICKS-21. Two independent packet writers with physical and logical slot checks."""
from contextlib import contextmanager, ExitStack
from dataclasses import replace
import json
from multiprocessing import get_context, parent_process
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from fence_restart import Coordinator, Scope, acquire, busy, generation, initialize, locked, submit
from stage_report import check
from tick_anchor_store import StaleHead, load, provision, transfer
from tick_anchors_report import start
from tick_deferred_profile import hashes
from tick_fanout import trial
from tick_handoff import commit_handoff
from tick_package import recover, stage_batch
from tick_package_profile import clone, inputs, verify
from tick_recovery import header
from tick_stall import CRASH, join_writer, locked as check_busy, partial, receive

SCOPE = Scope("lab", "synthetic", "ticks21")


def prepare(folder, count):
    templates = []
    for i in range(count):
        name = f"S{i:02}"
        a, b = [replace(s, symbol=name, role=i, assignment=f"{i+1:064X}") for s in inputs()]
        # Distinguish the two held packets even independently of assignment metadata.
        if i == 1:
            rows = tuple((*r[:4], "2", *r[5:]) if r[4] == "4" else r for r in b.rows)
            b = replace(b, rows=rows, reference=rows)
        journal = start(folder, name, a)
        proof = folder/(name+"-proof.sqlite")
        old = provision(proof, journal)
        stage_batch(proof, journal, old, (b, a))
        files = (*journal[:2], proof)
        templates.append((files, old.anchor.seal, (a, b), hashes(files)))
    return templates


def label(symbol, head):
    return f"{symbol}@{head.generation}"


def actor(folder, files, symbol, expected, hold, pipe):
    if parent_process() is None:
        raise RuntimeError("Test child required")
    stale = False

    def barrier(stage):
        nonlocal stale
        if not hold or stage != "written_1":
            return
        pipe.send("held")
        check(pipe.poll(180), "Writer timeout")
        command = pipe.recv()
        if command == "crash":
            os._exit(CRASH)
        check(command in ("resume", "resume_stale"), "Unexpected command")
        stale = command == "resume_stale"

    try:
        with acquire(folder, SCOPE, 1, label(symbol, expected)) as grant:
            check(grant is not None and load(files[2]) == expected, "Unexpected admission")
            pipe.send(grant)
            check(pipe.recv() == "write", "Writer did not get permission")
            check(recover(*files, hook=barrier, defer_verdict=True) == "recovered", "Replay failed")
            final = load(files[2])
            check(final.generation == expected.generation and final.pending is None
                  and final.anchor == expected.pending, "Unexpected final version")
            check(submit(folder, grant) == (not stale), "Wrong candidate decision")
        pipe.send("rejected" if stale else "done")
    finally:
        pipe.close()


@contextmanager
def participant(folder, files, src, hold=False):
    head = load(files[2])
    check(head.pending is not None and head.anchor.binding == header(src), "Wrong pending stream")
    ctx = get_context("spawn")
    parent, child = ctx.Pipe()
    proc = ctx.Process(target=actor, args=(folder, files, src.symbol, head, hold, child))
    proc.start()
    child.close()
    try:
        grant = receive(parent)
        check(grant.symbol == label(src.symbol, head), "Wrong grant")
        yield proc, parent, grant
    finally:
        parent.close()
        if proc.is_alive():
            proc.terminate()
            proc.join()
        proc.close()


def denied(folder, candidate):
    with acquire(folder, SCOPE, 1, candidate) as grant:
        check(grant is None, "Third admission or premature release")


def _checked_exit(folder, leader, grant, src, pending, proc):
    """Retire only the exact assignment after positive evidence of process death."""
    exited = join_writer(proc, CRASH)
    check(leader.leader.in_transaction and grant.scope == leader.scope == SCOPE
          and leader.folder == folder and grant.generation == leader.epoch and grant.slot in (0, 1)
          and pending.pending is not None and pending.anchor.binding == header(src)
          and grant.symbol == label(src.symbol, pending),
          "Wrong supervisor")
    return exited


def retire(folder, leader, grant, files, src, pending, proc, *, commit=commit_handoff):
    exited = _checked_exit(folder, leader, grant, src, pending, proc)
    outcome = commit(folder, grant, files[2], pending)
    successor = replace(pending, generation=pending.generation+1)
    check(outcome in ("applied", "replayed") and load(files[2]) == successor, "Unverified handoff")
    return exited, successor


def retire_split(folder, leader, grant, files, src, pending, proc):
    """TICKS-21 negative control only. Keep the two separate commits reproducible."""
    exited = _checked_exit(folder, leader, grant, src, pending, proc)
    with locked(folder, f"slot{grant.slot}", SCOPE) as slot:
        check(slot is not None, "Writer slot still busy")
        with locked(folder, "state", SCOPE) as db:
            check(generation(db) == leader.epoch, "Wrong dispatcher generation")
            key = (grant.generation, grant.slot, grant.symbol)
            predicate = "g=? AND slot=? AND symbol=? AND done=0"
            check(db.execute("SELECT COUNT(*) FROM work WHERE "+predicate, key).fetchone() == (1,),
                  "Assignment no longer outstanding")
            check(load(files[2]) == pending, "Changed confirmation")
            successor = transfer(files[2], pending)
            check(successor == replace(pending, generation=pending.generation+1),
                  "Reservation not retained")
            check(db.execute("DELETE FROM work WHERE "+predicate, key).rowcount == 1, "Lost grant")
    return exited, successor


def finish(leader, child):
    proc, pipe, grant = child
    check(receive(pipe) == "done", "Missing candidate")
    join_writer(proc, 0)
    check(leader.accept(grant.slot, grant.symbol), "Candidate not confirmed")
    check(not leader.accept(grant.slot, grant.symbol), "Duplicate confirmation")


def scenario(folder, templates, reference, failed, *, commit=commit_handoff):
    check(failed in (0, 1) and len(templates) >= 3, "Bad failure case")
    survivor = 1-failed
    folder.mkdir()
    authority = folder/"queue"
    authority.mkdir()
    initialize(authority, SCOPE)
    jobs = [clone(t[0], folder/str(i)) for i, t in enumerate(templates)]
    sources = [t[2] for t in templates]
    check(all(hashes(j) == t[3] for j, t in zip(jobs, templates, strict=True)), "Input changed")
    heads = [load(j[2]) for j in jobs]
    with locked(authority, "leader", SCOPE) as lock, ExitStack() as stack:
        leader = Coordinator(authority, SCOPE, 1, lock)
        owners = []
        for i in (0, 1):
            child = stack.enter_context(participant(authority, jobs[i], sources[i][0], True))
            owners.append(child)
            proc, pipe, grant = child
            check(grant.slot == i, "Wrong initial slot")
            pipe.send("write")
            check(receive(pipe) == "held" and proc.is_alive(), "Missing writer barrier")
        check(busy(authority, SCOPE) == (True, True), "Both slots must be busy")
        queued = label(sources[2][0].symbol, heads[2])
        denied(authority, queued)
        for i in (0, 1):
            check_busy(jobs[i], heads[i])
            partial(jobs[i], sources[i][1], heads[i])
        check(all(hashes(jobs[i]) == templates[i][3] for i in range(2, len(jobs))),
              "Queued inputs changed")
        waiting = hashes(jobs[survivor])
        crashed, command, stale = owners[failed]
        command.send("crash")
        join_writer(crashed, CRASH)
        physical = tuple(i == survivor for i in (0, 1))
        check(busy(authority, SCOPE) == physical, "Wrong physical release")
        denied(authority, queued)
        check(not leader.accept(stale.slot, stale.symbol), "Death counted as success")
        partial(jobs[failed], sources[failed][1], heads[failed])
        exited, new = retire(authority, leader, stale, jobs[failed], sources[failed][0],
                             heads[failed], crashed, commit=commit)
        check_busy(jobs[survivor], heads[survivor])
        check(hashes(jobs[survivor]) == waiting, "Handoff changed other instrument")

        # First dispatch a queued symbol, then recover the failed symbol on its new head.
        order = [2, failed, *range(3, len(jobs))]
        for i in order:
            with participant(authority, jobs[i], sources[i][0]) as child:
                _, pipe, grant = child
                check(grant.slot == failed and busy(authority, SCOPE) == (True, True),
                      "More than one slot became available")
                if i == failed:
                    check(grant.symbol == label(sources[i][0].symbol, new)
                          and not submit(authority, stale), "Stale grant accepted")
                pipe.send("write")
                finish(leader, child)
            check(busy(authority, SCOPE) == physical and owners[survivor][0].is_alive(),
                  "Second slot lost")
            check(hashes(jobs[survivor]) == waiting, "Blocked journal changed")
            if i != failed:
                check(hashes(jobs[i]) == reference[i], "Peer diverged")
        elapsed = (perf_counter_ns()-exited)/1e6
        check_busy(jobs[survivor], heads[survivor])
        partial(jobs[survivor], sources[survivor][1], heads[survivor])
        owners[survivor][1].send("resume")
        finish(leader, owners[survivor])
        check(busy(authority, SCOPE) == (False, False), "Leaked slot")
        with locked(authority, "state", SCOPE) as db:
            check(not db.execute("SELECT * FROM work").fetchall(), "Outstanding work")
            ready = db.execute("SELECT symbol FROM ready WHERE g=1").fetchall()
            check(sorted(r[0] for r in ready) == sorted(label(s[0].symbol, new if i == failed else heads[i])
                    for i, s in enumerate(sources)), "Missing or duplicate readiness")

    for i in (0, 1):
        verify(jobs[i], 3, templates[i][1], sources=sources[i])
        head = load(jobs[i][2])
        check(head.generation == 1+int(i == failed) and head.anchor == heads[i].pending,
              "Wrong stream generation")
        saved = hashes(jobs[i])
        try:
            transfer(jobs[i][2], heads[i])
        except StaleHead:
            pass
        else:
            raise AssertionError("Prior confirmation accepted")
        check(saved == hashes(jobs[i]), "Stale handoff changed data")
    for i, job in enumerate(jobs):
        n = 2 if i == failed else 3  # Generation 2 intentionally changes its proof file.
        check(hashes(job)[:n] == reference[i][:n], "Wrong final files")
    return dict(failed=failed, generations=[load(j[2]).generation for j in jobs[:2]],
                peers=len(jobs)-2, reused_slot=failed, admissions=order, ready=len(ready),
                busy_checks=4, after_retirement_ms=elapsed)


def report(count=10):
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        templates = prepare(folder, count)
        reference = {}
        trial(folder/"control", templates, 2, reference)
        return [scenario(folder/f"case-{i}", templates, reference, i) for i in (0, 1)]


if __name__ == "__main__":
    print(json.dumps(report(), indent=2))
