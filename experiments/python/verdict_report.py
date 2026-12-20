"""WARM-16. Reconstruct interrupted snapshots without writing to source archives."""
import argparse
from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from fence_restart import generation, locked
from integrity_report import inspect as verify_split, serialize
from prefetch_report import inspect as verify_prefetch
from recover_report import event
from stage_report import check, read, references
from verdict_recovery import Assignment, digest, prepare, reconcile


def snapshots(path, reference, *, rejections=False):
    """Use complete traces to validate the input. Supply only the selected evidence to recovery."""
    if rejections:
        stats = verify_split(path, reference, split=True)
        check(stats["mode"] in (1,2), "Expected WARM-13 rejection fixture")
    else:
        verify_prefetch(path, reference)
    context = (path/"ready_0.txt").read_text().split(":")[0]
    symbols = tuple(reference)
    active = [-1,-1]
    for row in read(path/"worker_10.tsv")[1:-1]:
        op, _, epoch, slot, role, _ = event(row)
        if op == "round":
            check(active == [-1,-1], "Unfinished grants")
        elif op == "grant":
            check(active[slot] == -1, "Overlapping grants")
            active[slot] = role
        elif op == "verify":
            check(active[slot] == role, "Unknown owner")
            rows = reference[symbols[role]]
            a = Assignment(context,epoch,slot,tuple(active),symbols,len(rows),digest(serialize(rows)))
            verdict = "rejected" if rejections else "verified"
            if not (path/f"{verdict}_{a.tag}.txt").is_file():
                continue
            keys = [kind+"_"+a.tag for kind in ("entered","candidate","offer",verdict)]
            if epoch > 1:
                keys.append("gap")
            # Reconstruct the epoch and queue at this boundary, not the final empty queue.
            files = {k:(path/(k+".txt")).read_bytes() for k in keys}
            files["epoch"] = a.marker("epoch",epoch)
            files["data_"+a.tag] = (path/f"data_{a.tag}.tsv").read_bytes()
            yield a, files
        elif op in ("discard","accept","reject"):
            check(active[slot] == role, "Unexpected completion")
            active[slot] = -1


def snapshot_state(folder, assignment):
    with locked(folder, "state", assignment.scope) as db:
        return (generation(db),tuple(db.execute("SELECT * FROM epoch ORDER BY g")),
                tuple(db.execute("SELECT * FROM work ORDER BY g,slot")),
                tuple(db.execute("SELECT * FROM ready ORDER BY g,symbol")),
                tuple(db.execute("SELECT * FROM receipts ORDER BY g,role")))


def trial(a, files, counts):
    verified = "verified_"+a.tag
    rejected = "rejected_"+a.tag
    key, opposite = (verified,rejected) if verified in files else (rejected,verified)
    expected = "recorded_verification" if key==verified else "recorded_rejection"
    counts["verified" if key==verified else "rejected"] += 1
    counts[f"slot_{a.slot}"] += 1
    if a.owners[1-a.slot] >= 0:
        counts["with_peer"] += 1
    for released in (False,True):
        current = dict(files,queue=a.marker("queue",a.queue(released)))
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            prepare(folder,a)
            before = snapshot_state(folder,a)
            if not released:
                missing = current.copy()
                del missing[key]
                cases = {
                    "missing":missing,
                    "torn":dict(current,**{key:current[key][:-9]}),
                    "competing":dict(current,**{opposite:a.marker(opposite,
                        ("4:" if key==verified else "0:")+a.binding+a.reference)}),
                    "stale":dict(current,epoch=a.marker("epoch",a.epoch-1 if a.epoch>1 else 2)),
                    "queue_torn":dict(current,queue=current["queue"][:-7]),
                }
                for name,invalid in cases.items():
                    try:
                        reconcile(folder,a,invalid)
                    except ValueError:
                        check(snapshot_state(folder,a) == before, "Refusal mutated the ledger")
                        counts[name+"_blocked"] += 1
                    else:
                        raise AssertionError("Unexpected reconciliation: "+name)
            check(reconcile(folder,a,current) == expected, "Wrong recovery outcome")
            state = snapshot_state(folder,a)
            check(state[0] == a.epoch+1 and state[1] == before[1]+((a.epoch+1,1),)
                  and state[2] == tuple(t for t in before[2] if t[1]!=a.slot)
                  and not state[3] and len(state[4]) == 1
                  and state[4][0][:4] == (a.epoch,a.slot,a.role,a.symbol)
                  and (state[4][0][4] == 0) == (key == verified), "Wrong durable state")
            check(reconcile(folder,a,current) == "already_recorded" and snapshot_state(folder,a)==state,
                  "Non-idempotent replay")
            counts["after_release" if released else "before_release"] += 1
            counts["duplicate_unchanged"] += 1


def report(reference, source, rejected_runs):
    counts = Counter()
    seen = set()
    for path in (source, *rejected_runs):
        for a,files in snapshots(path, reference, rejections=path!=source):
            identity = (a.context,a.epoch,a.role)
            check(identity not in seen, "Repeated archive")
            seen.add(identity)
            trial(a,files,counts)
    check(counts["verified"] == 10, "Incomplete positive control")
    return dict(counts)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("reference", type=Path)
    cli.add_argument("source", type=Path)
    cli.add_argument("rejections", nargs="*", type=Path)
    args = cli.parse_args()
    print(json.dumps(report(references(args.reference),args.source,args.rejections),indent=2))
