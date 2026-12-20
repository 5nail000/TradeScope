"""Synthetic checkpoints for the nine GRID-01 marks, plus an amended partial exit."""
from contextlib import closing
from dataclasses import replace
from decimal import Decimal as D
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from basket_cases import CONTRACTS, FIXTURE_AGE_MS, frames, run
from basket_restart import Journal, Policy, confirmed
from risk_window import window

POLICY = Policy("LAB", tuple(sorted(CONTRACTS.items())), FIXTURE_AGE_MS)


def plan(rows, **kwargs):
    return confirmed(POLICY, rows, flat_start=True, **kwargs)


def revised(rows):
    changed = list(rows)
    fill = replace(changed[3].fills[0], charges=D("-3"))
    changed[3] = replace(changed[3], fills=(fill,))
    return changed


def ranges(report):
    timeline = report["timeline"]
    return {(a["ms"],b["ms"]): window(timeline,a["ms"],b["ms"])
            for i,a in enumerate(timeline) for b in timeline[i+1:]}


def verify(rows, root):
    full = run(rows)
    periods = ranges(full)
    evidence = []
    for count in range(1,len(rows)+1):
        path = root / f"restart-{count}.db"
        prefix, tail = rows[:count], rows[count:]
        with closing(Journal(path)) as j:
            j.record(prefix)
            before = j.resume(plan(prefix), save=True)
            size = j.db.execute("SELECT length(body) FROM snapshots").fetchone()[0]
            # Make it impossible to pass by silently replaying the old fills.
            with j.db as db:
                db.execute("DELETE FROM frames")
        with closing(Journal(path)) as j:
            j.record(list(reversed(tail)) + tail)
            after = j.resume(plan(rows))
            if (after.restored != count or after.applied != len(tail)
                    or after.report != full or ranges(after.report) != periods):
                raise AssertionError(f"Divergence at mark {count}")
        timeline = before.report["timeline"]
        open_cycles = [c for c in before.report["cycles"] if c["end"] is None]
        evidence.append(dict(ms=prefix[-1].ms, restored=count, applied=after.applied,
                             positions=sum(x["positions"] for x in timeline[-1]["owners"].values()),
                             open_cycles=len(open_cycles), size_bytes=size,
                             lots={c["owner"]+" "+c["side"]: c["path"][-1]["lots"] for c in open_cycles},
                             before=timeline[-1]["total"], final=after.report["timeline"][-1]["total"],
                             drawdown=after.report["portfolio"]["drawdown"], periods=len(periods)))
    return evidence


def demo():
    rows = frames()
    with TemporaryDirectory() as folder:
        root = Path(folder)
        evidence = verify(rows, root)
        with closing(Journal(root / "correction.db")) as j:
            j.record(rows)
            for count in (3,4,8,9):
                j.resume(plan(rows[:count]), save=True)
            changed = revised(rows)
            j.record([changed[3]])
            amended = j.resume(plan(changed,revisions={300:1}),save=True)
            if amended.report != run(changed):
                raise AssertionError("Correction mismatch")
        return dict(synthetic=True, boundaries=evidence,
                    correction=dict(restored=amended.restored, applied=amended.applied,
                                    result=amended.report["timeline"][-1]["total"],
                                    drawdown=amended.report["portfolio"]["drawdown"]))


if __name__ == "__main__":
    print(json.dumps(demo(), default=str, indent=2))
