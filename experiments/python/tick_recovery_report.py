"""TICKS-03. Reproduce isolated restart failures on copies of accepted WARM-22 ticks."""
import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from repair_report import report as verify_warm
from stage_report import check, references
from tick_recovery import CUT, FIRST, LAST, OVERLAP, connect, recover_all, seed, sources


def trial(inputs, *, damage=None, late=None):
    """Late is a role and an ordinal in the immutable source, never a fabricated quote."""
    check(damage is None or late is None, "Use independent fault copies")
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for src in inputs:
            omit = late[1] if late and src.role == late[0] else None
            seed(folder/f"{src.role}.sqlite", src, omit)
        if damage is not None:
            # Logical payload damage in this disposable database only. Preserve its old seal.
            target = folder/f"{damage}.sqlite"
            with closing(connect(target)) as db, db:
                changed = db.execute("UPDATE pages SET body=body||'!' WHERE seq=2").rowcount
                check(changed == 1, "Fault injection missed")
            damaged = target.read_bytes()
        results = recover_all(folder, inputs)
        check(recover_all(folder, inputs) == results, "Cold reopening changed the result")
        if damage is not None:
            check(target.read_bytes() == damaged, "Damaged file was rewritten")
        return results


def compare(inputs):
    check(len(inputs) == 10 and [src.role for src in inputs] == list(range(10))
          and len({src.symbol for src in inputs}) == 10, "Incomplete warm handoff")
    groups = [Counter(r[0] for r in src.rows) for src in inputs]
    control = trial(inputs)
    check(all(r["status"] == "verified" and r["pages"] == 1505 for r in control.values()),
          "Incomplete control")
    near = max(i for i, t in enumerate(inputs[0].rows) if CUT-OVERLAP <= t[0] <= CUT)
    far = next(i for i, t in enumerate(inputs[1].rows)
               if i and t[0] == inputs[1].rows[i-1][0] and t[0] < CUT-OVERLAP)
    scenarios = {}
    for kind, role, index in (("damage", 0, None), ("overlap", 0, near), ("outside", 1, far)):
        actual = trial(inputs, damage=role) if index is None else trial(inputs, late=(role, index))
        healthy = {i for i in control if i != role and actual[i] == control[i]}
        check(len(healthy) == 9, "Neighbor journal changed")
        target = actual[role]
        detail = dict(affected_role=role, unaffected=len(healthy),
                      unaffected_ticks=sum(len(inputs[i].rows) for i in healthy), status=target["status"])
        if index is None:
            check(target == dict(status="blocked", reason="ValueError"), "Damage not isolated")
        else:
            at = inputs[role].rows[index][0]
            count = groups[role][at]
            check(target["status"] == "conflict", "Late tick not detected")
            for mode in target["modes"]:
                wanted = ("I", CUT-FIRST+mode["period"]) if kind == "overlap" else ("R", LAST-FIRST)
                check(mode["conflicts_ms"] == [at-FIRST] and mode["confirmed_ms"] == at-FIRST-1
                      and mode["versions"] == [[count-1, count]] and mode["full_ticks"] is None
                      and mode["detected"] == wanted, "Missing conflict evidence")
            detail["modes"] = target["modes"]
        scenarios[kind] = detail
    return dict(control=dict(instruments=len(inputs), modes=2*len(inputs),
                             ticks=sum(len(src.rows) for src in inputs),
                             multiple_ms=sum(n > 1 for c in groups for n in c.values()),
                             records=sum(r["pages"] for r in control.values())), scenarios=scenarios)


def report(ref, baseline, run):
    proof = verify_warm(ref, baseline, run)
    inputs = tuple(sources(run, ref))
    check(proof["fresh"] == len(inputs) and proof["ticks"] == sum(len(s.rows) for s in inputs),
          "Unexpected WARM-22 selection")
    return compare(inputs)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    for arg in ("reference", "baseline", "run"):
        cli.add_argument(arg, type=Path)
    args = cli.parse_args()
    print(json.dumps(report(references(args.reference), args.baseline, args.run), indent=2))
