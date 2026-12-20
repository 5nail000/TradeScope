"""TICKS-22. Interrupt only spawned transaction helpers in a fresh temporary fixture."""
from dataclasses import replace
import json
from multiprocessing import get_context, parent_process
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from fence_restart import busy, locked
from stage_report import check
from tick_anchor_store import load
from tick_deferred_profile import hashes
from tick_dual_stall import denied, prepare, scenario
from tick_fanout import trial
from tick_handoff import commit_handoff

CUTS = ("before_change", "after_generation", "after_release", "before_commit", "after_commit")
EXIT = 90


def helper(folder, grant, proof, expected, point):
    if parent_process() is None:
        raise RuntimeError("Test child required")

    def cut(stage):
        if point == stage:
            os._exit(EXIT)

    commit_handoff(folder, grant, proof, expected, cut)


def interrupt(folder, grant, proof, expected, point):
    check(point in CUTS, "Unknown interruption")
    proc = get_context("spawn").Process(target=helper, args=(folder, grant, proof, expected, point))
    proc.start()
    try:
        proc.join(45)
        check(proc.exitcode == EXIT, "Transaction helper missed the barrier")
    finally:
        if proc.is_alive():
            proc.terminate()
            proc.join()
        proc.close()


def inspect(folder, grant, proof, expected, committed):
    # Reopen both databases after the helper exited, before attempting recovery.
    successor = replace(expected, generation=expected.generation+1)
    head = load(proof)
    check(head == (successor if committed else expected), "Partial generation change")
    check(busy(folder, grant.scope) == tuple(i != grant.slot for i in range(2)), "Other owner lost")
    with locked(folder, "state", grant.scope) as db:
        work = db.execute("SELECT g,slot,symbol,done FROM work ORDER BY slot").fetchall()
        own = [r for r in work if r[1] == grant.slot]
        peer = [r for r in work if r[1] != grant.slot]
        check(own == ([] if committed else [(grant.generation, grant.slot, grant.symbol, 0)]),
              "Partial slot release")
        check(len(peer) == 1 and peer[0][3] == 0, "Other assignment lost")
        check(not db.execute("SELECT * FROM ready").fetchall(), "False readiness")
        table = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='handoffs'").fetchone()
        receipts = db.execute("SELECT g,slot,symbol FROM handoffs").fetchall() if table else []
        check(receipts == ([(grant.generation, grant.slot, grant.symbol)] if committed else []),
              "Partial receipt")
    if not committed:
        denied(folder, "waiting@1")
    return dict(generation=head.generation, work=len(work), receipts=len(receipts), ready=0)


def report(count=10):
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        templates = prepare(folder, count)
        reference = {}
        trial(folder/"control", templates, 2, reference)
        results = []
        for failed in (0, 1):
            cuts = {}

            def exercise(authority, grant, proof, pending):
                for point in CUTS:
                    interrupt(authority, grant, proof, pending, point)
                    cuts[point] = inspect(authority, grant, proof, pending, point == "after_commit")
                files = (authority/"state.sqlite", proof)
                saved = hashes(files)
                outcome = commit_handoff(authority, grant, proof, pending)
                check(outcome == "replayed" and hashes(files) == saved, "Retry changed files")
                return outcome

            result = scenario(folder/f"slot-{failed}", templates, reference, failed, commit=exercise)
            results.append(dict(cuts=cuts, result=result))
        return results


if __name__ == "__main__":
    print(json.dumps(report()))
