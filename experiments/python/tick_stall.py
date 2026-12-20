"""TICKS-20. Hold the first of two recovery slots inside a real test transaction."""
from contextlib import contextmanager, ExitStack
from decimal import Decimal
import json
from multiprocessing import get_context, parent_process
from multiprocessing.connection import wait
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from stage_report import check
from tick_anchor_store import StaleHead, evaluate_stored, load, transfer
from tick_deferred_profile import hashes
from tick_excursions import Position
from tick_fanout import prepare, trial, worker
from tick_package import recover
from tick_package_profile import clone, verify
from tick_package_report import cold
from tick_recovery import FIRST, LAST
from tick_versions import sealed_view

CRASH = 89


def held_worker(pipe, files):
    if parent_process() is None:
        raise RuntimeError("Test child required")

    def hold(stage):
        if stage != "written_1":
            return
        pipe.send(("held", perf_counter_ns()))
        check(pipe.poll(120), "Release barrier timed out")
        command = pipe.recv()
        if command == "crash":
            os._exit(CRASH)
        check(command == "resume", "Wrong barrier command")

    try:
        pipe.send("ready")
        check(pipe.recv() == "start", "Expected start")
        status = recover(*files, hook=hold, defer_verdict=True)
        pipe.send((status, perf_counter_ns()))
    finally:
        pipe.close()


@contextmanager
def process(files, held):
    ctx = get_context("spawn")
    parent, child = ctx.Pipe()
    proc = ctx.Process(target=held_worker if held else worker, args=(child, files))
    proc.start()
    child.close()
    try:
        yield proc, parent
    finally:
        parent.close()
        if proc.is_alive():
            proc.terminate()
            proc.join()
        proc.close()


def receive(pipe):
    check(pipe.poll(45), "Expected worker response")
    return pipe.recv()


def locked(files, pending):
    try:
        transfer(files[2], pending)
    except sqlite3.OperationalError as exc:
        if exc.sqlite_errorcode != sqlite3.SQLITE_BUSY:
            raise
    else:
        raise AssertionError("Transferred while the original writer held the store")
    check(load(files[2]) == pending, "Changed locked confirmation")


def partial(files, src, pending):
    _, verdict, _ = sealed_view(*files[:2], src)
    check(verdict["arrivals"] == 2 and verdict["status"] == "conflict", "Wrong durable prefix")
    pos = Position("paused", src.symbol, "SELL", Decimal(100), Decimal(1), FIRST, LAST, 0, 0)
    sample = evaluate_stored([pos], {"paused": "one"}, {src.symbol: (*files[:2], src)},
                             {src.symbol: files[2]})
    check(load(files[2]) == pending and not sample["eligible"]
          and sample["coverage"][src.symbol].get("error") == "PendingUpdate",
          "Partial recovery was published")


def join_writer(proc, expected):
    proc.join(30)
    check(not proc.is_alive() and proc.exitcode == expected, "No proof of writer exit")
    return perf_counter_ns()


def dispatch(jobs, src, pending, reference, action):
    """Observe actual worker completions. A hold notice never frees a slot."""
    check(action in ("resume", "crash") and len(jobs) >= 3, "Bad stall scenario")
    with ExitStack() as stack:
        children = [stack.enter_context(process(files, i == 0)) for i, files in enumerate(jobs)]
        for _, pipe in children:
            check(receive(pipe) == "ready", "Child did not start")
        owner, barrier = children[0]
        barrier.send("start")
        active = {barrier: 0}
        message, held = receive(barrier)
        check(message == "held" and owner.is_alive(), "Writer did not reach transaction")
        locked(jobs[0], pending)
        partial(jobs[0], src, pending)
        saved = hashes(jobs[0])
        admitted = 1
        completed = []
        last_end = held
        while admitted < len(jobs) or len(active) > 1:
            while admitted < len(jobs) and len(active) < 2:
                pipe = children[admitted][1]
                active[pipe] = admitted
                pipe.send("start")
                admitted += 1
            ready = wait(list(active), timeout=45)
            check(ready and barrier not in ready and owner.is_alive(), "Owner lost during hold")
            for pipe in ready:
                key = active.pop(pipe)
                state, begin, end, _ = pipe.recv()
                check(state == "recovered" and held <= last_end <= begin <= end,
                      "Unexpected completion or overlapping peer slots")
                check(hashes(jobs[key]) == reference[key], "Neighbor history differs")
                completed.append(key)
                last_end = end
        check(active == {barrier: 0} and completed == list(range(1, len(jobs))), "Wrong slot owner")
        locked(jobs[0], pending)
        check(hashes(jobs[0]) == saved and owner.is_alive(), "Paused writer changed")
        release = perf_counter_ns()
        barrier.send(action)
        if action == "resume":
            status, end = receive(barrier)
            check(status == "recovered" and end >= release, "Writer did not complete")
        exited = join_writer(owner, CRASH if action == "crash" else 0)
        del active[barrier]
        if action == "crash":
            partial(jobs[0], src, pending)
            next_head = transfer(jobs[0][2], pending)
            check(next_head.generation == pending.generation+1
                  and next_head.pending == pending.pending, "Lost reservation")
            check(not active, "Replacement requires confirmed vacancy")
            cold(jobs[0], "recovered", deferred=True)
        check(not active, "Unreleased slot")
        finished = perf_counter_ns()
        for proc, pipe in children[1:]:
            pipe.send("stop")
            join_writer(proc, 0)
        return dict(peers=len(completed), busy_checks=2, held_ms=(release-held)/1e6,
                    peers_ms=(last_end-held)/1e6,
                    after_exit_ms=(finished-exited)/1e6 if action == "crash" else None)


def scenario(folder, templates, reference, action):
    folder.mkdir()
    jobs = []
    for i, (files, _, _, original) in enumerate(templates):
        copy = clone(files, folder/str(i))
        check(hashes(copy) == original, "Input differs from control")
        jobs.append(copy)
    pending = load(jobs[0][2])
    _, first, sources, _ = templates[0]
    result = dispatch(jobs, sources[1], pending, reference, action)
    verify(jobs[0], 3, first, sources=sources)
    final = load(jobs[0][2])
    check(final.anchor == pending.pending and final.pending is None
          and final.generation == pending.generation + int(action == "crash"), "Wrong final head")
    # Generation changes the proof file in the crash case. Both tick files must match.
    check(hashes(jobs[0])[:2] == reference[0][:2], "Journal or mark differs from control")
    if action == "resume":
        check(hashes(jobs[0]) == reference[0], "Unexpected confirmation change")
    for i in range(1, len(jobs)):
        check(hashes(jobs[i]) == reference[i], "Peer changed during takeover")
    saved = hashes(jobs[0])
    try:
        transfer(jobs[0][2], pending)
    except StaleHead:
        pass
    else:
        raise AssertionError("Accepted stale handoff")
    cold(jobs[0], "already_confirmed", deferred=True)
    check(hashes(jobs[0]) == saved, "Replay or stale handoff changed the result")
    return dict(result, generation=final.generation, arrivals=final.anchor.count)


def report(count=10):
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        templates = prepare(folder, count)
        reference = {}
        trial(folder/"control", templates, 2, reference)
        return {action: scenario(folder/action, templates, reference, action)
                for action in ("resume", "crash")}


if __name__ == "__main__":
    print(json.dumps(report(), indent=2))
