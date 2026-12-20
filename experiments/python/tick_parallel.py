"""TICKS-05. Parallel recovery in disposable SQLite journals, no terminal or network."""
from contextlib import closing
from itertools import chain, islice, zip_longest
from multiprocessing import get_context, parent_process
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

from stage_report import check
from tick_journal_report import pages
from tick_recovery import (COMPLETE_SIZE, CUT, FIRST, PREFIX_SIZE, connect, records,
                           restore, seed, store, verify)

# The first 75 seconds after the TICKS-03 cursor, both sampling periods aligned.
STEP = 375
MID = PREFIX_SIZE + STEP
CRASHES = {"writing": PREFIX_SIZE, "checkpoint": MID, "committed": COMPLETE_SIZE}
EXIT = 83


def inspect(db, src):
    """Validate a saved cursor against the immutable replay, never trust head alone."""
    heads = db.execute("SELECT id,seq,hash FROM head").fetchall()
    check(len(heads) == 1 and heads[0][0] == 1, "Missing or ambiguous cursor")
    _, seq, seal = heads[0]
    check(seq in (PREFIX_SIZE, MID, COMPLETE_SIZE), "Unsupported cursor")
    if seq != COMPLETE_SIZE:
        expected = chain(records(src, 0, FIRST-1), islice(records(src, 1, CUT), seq-PREFIX_SIZE))
        for page, body in zip_longest(pages(db), expected):
            check(page is not None and body is not None and page[1] == body,
                  "Checkpoint diverges from archive")
    else:
        restore(db, src, True)
    return seq, seal


def recover(path, src, hook=None):
    """A committed final page is never a substitute for the read-only verification."""
    with closing(connect(path)) as db:
        with db:
            db.execute("BEGIN IMMEDIATE")
            seq, seal = inspect(db, src)
            if seq == PREFIX_SIZE:
                store(db, seq, seal, islice(records(src, 1, CUT), STEP))
                if hook:
                    hook("writing")
        if seq == PREFIX_SIZE and hook:
            hook("checkpoint")
        if seq != COMPLETE_SIZE:
            with db:
                db.execute("BEGIN IMMEDIATE")
                seq, seal = inspect(db, src)
                check(seq == MID, "Unexpected intermediate cursor")
                store(db, seq, seal, islice(records(src, 1, CUT), STEP, None))
            if hook:
                hook("committed")
    return verify(path, src)


def worker(path, src, endpoint, fault):
    check(parent_process() is not None, "A temporary worker is required")
    with endpoint:
        def gate(stage):
            if stage == "writing":
                # All ten independent write transactions must overlap.
                endpoint.send(("held", src.role))
                check(endpoint.poll(90) and endpoint.recv() == "go", "Missing release")
            if stage == fault:
                os._exit(EXIT)
        result = recover(path, src, gate)
        endpoint.send(("result", src.role, result))


def receive(endpoint, deadline):
    check(endpoint.poll(max(0, deadline-monotonic())), "Worker deadline exceeded")
    return endpoint.recv()


def run_workers(folder, inputs, fault=None, target=None):
    """Only stop children created here. No readiness message can survive an abrupt exit."""
    check((fault is None and target is None) or
          (fault in CRASHES and target in {s.role for s in inputs}), "Unknown interruption")
    check(len({s.role for s in inputs}) == len(inputs) and
          all(type(s.role) is int and 0 <= s.role < 10 for s in inputs), "Duplicate or invalid role")
    ctx = get_context("spawn")
    jobs = {}
    deadline = monotonic()+90
    try:
        for src in inputs:
            parent, child = ctx.Pipe()
            proc = ctx.Process(target=worker, args=(folder/f"{src.role}.sqlite", src, child,
                                                    fault if src.role == target else None))
            try:
                proc.start()
            except BaseException:
                parent.close()
                raise
            finally:
                child.close()
            jobs[src.role] = proc, parent
        for role, (_, endpoint) in jobs.items():
            check(receive(endpoint, deadline) == ("held", role), "No simultaneous write")
        if target is not None:
            proc, endpoint = jobs[target]
            endpoint.send("go")
            proc.join(max(0, deadline-monotonic()))
            check(proc.exitcode == EXIT, "Unexpected crash status")
            try:
                # The only writer has already exited. Windows may signal a broken
                # pipe instead of EOF. Any buffered message is still a failure.
                endpoint.recv()
            except (EOFError, BrokenPipeError):
                pass
            else:
                raise ValueError("Interrupted worker reported readiness")
        for role, (_, endpoint) in jobs.items():
            if role != target:
                endpoint.send("go")
        results = {}
        for role, (proc, endpoint) in jobs.items():
            if role != target:
                message, reported, result = receive(endpoint, deadline)
                proc.join(max(0, deadline-monotonic()))
                check((message, reported, proc.exitcode) == ("result", role, 0), "Bad worker result")
                results[role] = result
        return results
    finally:
        for proc, endpoint in jobs.values():
            endpoint.close()
            if proc.is_alive():
                proc.terminate()
            proc.join()
            proc.close()


def trial(inputs, *, fault=None, target=None):
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for src in inputs:
            check(type(src.role) is int and 0 <= src.role < 10, "Invalid role")
            seed(folder/f"{src.role}.sqlite", src)
        results = run_workers(folder, inputs, fault, target)
        for src in inputs:
            if src.role != target:
                check(verify(folder/f"{src.role}.sqlite", src) == results[src.role],
                      "Neighbor changed on reopen")
        if target is None:
            return results, None
        src = next(s for s in inputs if s.role == target)
        path = folder/f"{target}.sqlite"
        # Open writable first so SQLite can roll back any unfinished transaction.
        with closing(connect(path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            seq, _ = inspect(db, src)
        check(seq == CRASHES[fault] and target not in results, "Wrong crash boundary")
        if seq < COMPLETE_SIZE:
            try:
                verify(path, src)
            except ValueError:
                pass
            else:
                raise ValueError("Partial journal incorrectly verified")
        restored = recover(path, src)
        saved = path.read_bytes()
        check(recover(path, src) == restored and saved == path.read_bytes(), "Unstable restart")
        return results, (seq, restored)
