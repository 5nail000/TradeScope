"""TICKS-08. Recover a journal prefix without passing old ticks to the recovery function."""
import argparse
from contextlib import closing
from itertools import islice
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from stage_report import check
from tick_late import BOUNDARY
from tick_late_report import earlier
from tick_parallel import STEP
from tick_parallel_report import load
from tick_recovery import CUT, FIRST, OVERLAP, connect, records, seed, store
from tick_revision import revise, stages
from tick_revision_report import cases, validate
from tick_witness import enroll, resume_checked


def capture(path, mark, src):
    seed(path, src)
    with closing(connect(path)) as db, db:
        seq, seal = db.execute("SELECT seq,hash FROM head").fetchone()
        store(db, seq, seal, islice(records(src, 1, CUT), STEP))
    enroll(mark, src)


def report(inputs):
    check([s.role for s in inputs] == list(range(10)) and len({s.symbol for s in inputs}) == 10,
          "Incomplete archive")
    other, target = inputs[:2]
    check((other.symbol, target.symbol) == ("EURUSD", "GBPUSD"), "Unexpected profile")
    rows = target.rows
    near = max(i for i, row in enumerate(rows) if BOUNDARY-OVERLAP <= row[0] < BOUNDARY)
    far = max(i for i, row in enumerate(rows) if i and row[0] == rows[i-1][0]
              and row[0] < BOUNDARY-OVERLAP)
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        recovered, results, sizes = {}, {}, set()
        total = 0
        for src in inputs:
            path = folder/f"{src.role}.sqlite"
            mark = folder/f"{src.role}-witness.sqlite"
            capture(path, mark, earlier(src, {near, far}) if src.role == 1 else src)
            before, result = resume_checked(path, mark, src)
            # Independent test oracle. It is not an input to resume_checked().
            expected = tuple(row for i, row in enumerate(src.reference)
                             if row[0] <= BOUNDARY and (src.role != 1 or i not in (near, far)))
            check(before.rows == before.reference == expected, "Recovered different ticks")
            check(result["status"] == ("conflict" if src.role == 1 else "verified"),
                  "Unexpected status")
            saved = (path.read_bytes(), mark.read_bytes())
            check(resume_checked(path, mark, src) == (before, result)
                  and saved == (path.read_bytes(), mark.read_bytes()), "Unstable restart")
            total += len(expected)
            with closing(connect(mark, "ro")) as db:
                sizes.add((db.execute("SELECT length(value) FROM witness").fetchone()[0],
                           mark.stat().st_size))
            recovered[src.role], results[src.role] = before, result
        check(len(sizes) == 1, "Different witness footprints")
        logical, physical = sizes.pop()
        positions, advisers = cases(recovered[1], recovered[0], rows[far][0], rows[near][0])
        target_states = stages(folder/"1.sqlite", recovered[1], target)
        peer_states = stages(folder/"0.sqlite", recovered[0], other)
        baseline = None
        for observed, peer in zip(target_states, peer_states, strict=True):
            samples = revise(positions, advisers, {target.symbol: observed, other.symbol: peer})
            validate(samples, positions, advisers, {target.symbol: recovered[1], other.symbol: recovered[0]},
                     rows[far][0], rows[near][0])
            check(baseline is None or baseline == samples, "Cadence mismatch")
            baseline = samples
        return dict(instruments=len(inputs), recovered_ticks=total, boundary_ms=BOUNDARY-FIRST,
                    verified=sum(r["status"] == "verified" for r in results.values()),
                    modes=results[1]["modes"], payload=logical, witness_file=physical,
                    eligible=[len(s["eligible"]) for s in baseline])


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    for arg in ("reference", "baseline", "run"):
        cli.add_argument(arg, type=Path)
    args = cli.parse_args()
    print(json.dumps(report(load(args.reference, args.baseline, args.run)), indent=2))
