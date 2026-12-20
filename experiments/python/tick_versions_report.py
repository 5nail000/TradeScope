"""TICKS-09. Interrupted recovery followed by different snapshots of one archival stream."""
import argparse
from multiprocessing import get_context, parent_process
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from stage_report import check
from tick_late import BOUNDARY, groups
from tick_late_report import earlier
from tick_parallel_report import load
from tick_recovery import FIRST, OVERLAP
from tick_versions import observe, prepare
from tick_witness import resume_checked
from tick_witness_report import capture


def stop_child(path, mark, src, point):
    if parent_process() is None:
        raise RuntimeError("child required")

    def cut(stage):
        if point == stage:
            os._exit(85)

    if point in ("planned", "writing", "pages", "done"):
        resume_checked(path, mark, src, cut)
    else:
        observe(path, mark, src, cut)


def interrupt(path, mark, src, point):
    proc = get_context("spawn").Process(target=stop_child, args=(path, mark, src, point))
    proc.start()
    try:
        proc.join(45)
        check(proc.exitcode == 85, "Interruption not reached")
    finally:
        if proc.is_alive():
            proc.terminate()
            proc.join()
        proc.close()


def oracle(before, *available):
    old = groups(before)
    other = [groups(src) for src in available]
    stamps = set(old).union(*other)
    changed = {}
    for t in stamps:
        variants = {rows.get(t, ()) for rows in other}
        if t <= BOUNDARY:
            variants.add(old.get(t, ()))
        if len(variants) > 1:
            changed[t] = variants
    return changed


def describe(result):
    return dict(status=result["status"], arrivals=result["arrivals"],
                through_ms=None if result["confirmed"] is None else result["confirmed"]-FIRST,
                groups={str(t-FIRST): sorted(map(len, variants))
                        for t, variants in sorted(result["conflicts"].items())})


def case(before, planned, current, point, second):
    with TemporaryDirectory() as tmp:
        path, mark = Path(tmp)/"ticks.sqlite", Path(tmp)/"mark.sqlite"
        capture(path, mark, before)
        prepare(path, mark)
        interrupt(path, mark, planned, point)
        interrupt(path, mark, current, second)
        first = observe(path, mark, current)
        missing = point == "writing"
        available = (current,) if missing else (planned, current)
        expected = oracle(before, *available)
        check(first["conflicts"] == expected and first["full_ticks"] is None and
              first["status"] == ("missing_plan" if missing else "conflict") and
              first["confirmed"] == (None if missing else min(expected)-1), "Incorrect first verdict")
        saved = path.read_bytes(), mark.read_bytes()
        check(observe(path, mark, current) == first and saved == (path.read_bytes(), mark.read_bytes()),
              "Duplicate arrival or unstable result")
        output = {"first": describe(first)}
        if missing:
            # Explicit source replay. A digest alone could not supply this snapshot.
            returned = observe(path, mark, planned)
            expected = oracle(before, planned, current)
            check(returned["status"] == "conflict" and returned["full_ticks"] is None and
                  returned["confirmed"] == min(expected)-1 and returned["conflicts"] == expected,
                  "Lost later evidence when plan returned")
            output["returned"] = describe(returned)
        return output


def report(inputs):
    src = inputs[1]
    near = max(i for i, row in enumerate(src.rows) if BOUNDARY-OVERLAP <= row[0] < BOUNDARY)
    far = max(i for i, row in enumerate(src.rows) if i and row[0] == src.rows[i-1][0]
              and row[0] < BOUNDARY-OVERLAP)
    before, planned = earlier(src, {near, far}), earlier(src, {far})
    return {f"{point}_{kind}": case(before, planned, current, point, second)
            for point, second in (("writing", "recording"), ("pages", "recorded"))
            for kind, current in (("new", src), ("reverted", before))}


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    for arg in ("reference", "baseline", "run"):
        cli.add_argument(arg, type=Path)
    args = cli.parse_args()
    print(json.dumps(report(load(args.reference, args.baseline, args.run)), indent=2))
