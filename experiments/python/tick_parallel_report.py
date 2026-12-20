"""TICKS-05. WARM-22 replay, read-only archive inputs and aggregate output."""
import argparse
import json
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

from repair_report import report as verify_warm
from stage_report import check, references
from tick_parallel import CRASHES, trial
from tick_recovery import COMPLETE_SIZE, sources


def load(reference, baseline, run):
    # SQLite may update shared-memory sidecars even for readers. Use private copies.
    ref = references(reference)
    with TemporaryDirectory() as tmp:
        copies = []
        for i, original in enumerate((baseline, run)):
            dest = Path(tmp)/str(i)/original.name
            dest.mkdir(parents=True)
            for path in original.iterdir():
                if path.is_file() and path.name != "grants.sqlite-shm":
                    copyfile(path, dest/path.name)
            copies.append(dest)
        proof = verify_warm(ref, *copies)
        inputs = tuple(sources(copies[1], ref))
        check(proof["fresh"] == len(inputs) and proof["ticks"] == sum(len(s.rows) for s in inputs),
              "Incomplete warm handoff")
        return inputs


def compare(inputs):
    check(len(inputs) == 10 and [s.role for s in inputs] == list(range(10))
          and len({s.symbol for s in inputs}) == 10, "Expected ten distinct sources")
    control, _ = trial(inputs)
    check(len(control) == 10 and all(r["status"] == "verified" and r["pages"] == COMPLETE_SIZE
          for r in control.values()), "Control did not verify")
    cases = {}
    for fault, target in zip(CRASHES, (0, 1, 9), strict=True):
        peers, (cursor, recovered) = trial(inputs, fault=fault, target=target)
        check(peers == {k: v for k, v in control.items() if k != target}, "Isolation failed")
        check(recovered == control[target], "Recovery differs from control")
        cases[fault] = dict(target=target, unaffected=len(peers), recovered_from=cursor,
                            resumed_pages=COMPLETE_SIZE-cursor, recovered_modes=len(recovered["modes"]))
    return dict(instruments=len(inputs), modes=sum(len(r["modes"]) for r in control.values()),
                ticks=sum(len(s.rows) for s in inputs), pages=sum(r["pages"] for r in control.values()),
                cases=cases)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    for arg in ("reference", "baseline", "run"):
        cli.add_argument(arg, type=Path)
    args = cli.parse_args()
    print(json.dumps(compare(load(args.reference, args.baseline, args.run)), indent=2))
