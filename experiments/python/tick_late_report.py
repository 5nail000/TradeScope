"""TICKS-06. Replay late publication by hiding archived rows only in the first snapshot."""
import argparse
from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from stage_report import check
from tick_late import BOUNDARY, resume_late
from tick_parallel import run_workers, trial
from tick_parallel_report import load
from tick_recovery import FIRST, LAST, OVERLAP, PERIODS, seed


def earlier(src, omitted):
    check(omitted and all(type(i) is int and 0 <= i < len(src.rows) and
                          src.rows[i][0] <= BOUNDARY for i in omitted), "Wrong omitted ordinal")
    rows = tuple(row for i, row in enumerate(src.rows) if i not in omitted)
    return replace(src, rows=rows, reference=rows)


def check_trace(trace, stamps):
    nearby = sorted(t for t in stamps if BOUNDARY-OVERLAP <= t <= BOUNDARY)
    for period in PERIODS:
        wanted = []
        if nearby:
            wanted.append(("I", BOUNDARY+period, nearby))
        if len(nearby) < len(stamps):
            wanted.append(("R", LAST, sorted(stamps)))
        expected = [dict(period=period, kind=kind, window_end_ms=end-FIRST,
                         conflicts_ms=[t-FIRST for t in times], confirmed_ms=min(times)-FIRST-1)
                    for kind, end, times in wanted]
        check([row for row in trace if row["period"] == period] == expected, "Wrong detection stage")


def interrupted(inputs, control, role, omitted):
    after = inputs[role]
    before = earlier(after, omitted)
    prior = tuple(before if src.role == role else src for src in inputs)
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for src in prior:
            seed(folder/f"{src.role}.sqlite", src)
        peers = run_workers(folder, prior, "checkpoint", role)
        check(peers == {k: v for k, v in control.items() if k != role}, "Neighbor changed")
        target = folder/f"{role}.sqlite"
        result, trace = resume_late(target, before, after)
        saved = target.read_bytes()
        check(resume_late(target, before, after) == (result, trace) and target.read_bytes() == saved,
              "Second resume changed journal")
        stamps = {after.rows[i][0] for i in omitted}
        check_trace(trace, stamps)
        check(result["status"] == "conflict" and len(result["modes"]) == 2, "False readiness")
        return dict(unaffected=len(peers), versions=result["modes"][0]["versions"],
                    through_ms=result["modes"][0]["confirmed_ms"], trace=trace)


def compare(inputs):
    check([s.role for s in inputs] == list(range(10)) and
          len({s.symbol for s in inputs}) == 10, "Incomplete sources")
    control, _ = trial(inputs)
    check(all(row["status"] == "verified" for row in control.values()), "Unverified control")
    role = 1
    rows = inputs[role].rows
    near = max(i for i, row in enumerate(rows) if BOUNDARY-OVERLAP <= row[0] <= BOUNDARY)
    far = max(i for i, row in enumerate(rows) if i and row[0] == rows[i-1][0]
              and row[0] < BOUNDARY-OVERLAP)
    cases = {key: interrupted(inputs, control, role, omitted)
             for key, omitted in (("near", {near}), ("far", {far}), ("both", {near, far}))}
    return dict(boundary_ms=BOUNDARY-FIRST, instruments=len(inputs),
                ticks=sum(len(s.rows) for s in inputs), cases=cases)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    for arg in ("reference", "baseline", "run"):
        cli.add_argument(arg, type=Path)
    args = cli.parse_args()
    print(json.dumps(compare(load(args.reference, args.baseline, args.run)), indent=2))
