"""WARM-15. Reconcile previews, both replacements, the rotation and every subsequent verdict."""
import argparse
from collections import Counter
import json
from pathlib import Path
from statistics import median

from cost_report import ADMIT, ROUND, isolation, inspect as baseline
from integrity_report import FIRST, LAST, digest, inspect as verify_ticks, serialize
from recover_report import event, seal
from stage_report import check, read, references

FIRST_KEY = "1_0_0"


def check_changes(path, ref):
    context = (path/"ready_0.txt").read_text().split(":")[0]
    symbol = next(iter(ref))
    rows = ref[symbol]
    count = len(rows)
    checksum = digest(serialize(rows))
    binding = f"{FIRST_KEY}:{symbol}:{FIRST}:{LAST}:{count}:"
    original = binding + checksum
    swapped = binding + checksum[1:] + checksum[0]
    check(original != swapped, "Ineffective checksum substitution")
    names = set()
    for i, (n, proof) in enumerate(((count+1,original),(count,swapped)), 1):
        for name, body in (
            ("challenge", FIRST_KEY),
            ("replaced", FIRST_KEY+":denied:3"),
            ("refused", f"{FIRST_KEY}:{count}:{original}:{n}:{proof}"),
        ):
            marker = f"{name}_{i}"
            names.add(marker+".txt")
            check((path/(marker+".txt")).read_text().strip() == seal(f"{context}:{marker}:{body}"),
                  "Missing or inconsistent substitution evidence")
    check(names == {p.name for p in path.iterdir() if p.name.startswith(
        ("challenge_", "replaced_", "refused_"))}, "Unexpected substitution evidence")


def operations(rows, key, *, change=0, other=None, bounds=None, verify_us=None):
    """Check all measured calls in order. Never mix fixture waits with accepted samples."""
    generation, slot, role = map(int, key.split("_"))
    check((generation == 2 and not change) or (key == FIRST_KEY and change in (0,1,2)),
          "Unexpected attempt")
    label = key+(f"_change{change}" if change else "")
    gap = ["read_gap"] if generation == 2 else []
    probe = []
    if slot == 1 and other is not None:
        probe.append("slot_0")
        if len(rows) == 33:
            probe.append(f"absent_2_0_{other}")
    before = ROUND + gap + probe + [f"slot_{slot}", "exists_"+key] + ADMIT + gap
    outside = ["read_candidate_"+key, "read_offer_"+key]
    after = [outside[1]] + ROUND + gap + [f"slot_{slot}"] + ADMIT + gap + [outside[0]]
    if generation == 2:
        after.extend(["write_verified_"+key, "log_verify", "log_accept", "write_queue"])
    elif not change:
        # CurrentRound stops at the changed epoch, then validates the new, empty queue.
        after = [outside[1],"guards","read_epoch",outside[0]] + ROUND + [
            "read_gap","slot_0","slot_1","read_rotated","log_discard"] + ROUND + ["read_gap","log_round"]
    phases = (("before",before),("outside",outside),("after",after))
    expected = [(phase, op) for phase, names in phases for op in names]
    check(len(rows) == len(expected), "Wrong operation count")
    end = Counter()
    measures = Counter()
    check((bounds is None) == bool(change), "Missing timing bounds")
    for row, (phase, op) in zip(rows, expected):
        check(len(row) == 6 and row[:3] == [label,phase,op], "Unexpected operation or binding")
        start, duration, digest_us = map(int,row[3:])
        check(start >= end[phase] and 0 <= digest_us <= duration, "Overlapping or invalid interval")
        if not op.startswith(("read_", "write_")):
            check(not digest_us, "Digest on wrong operation")
        if op == "log_verify":
            check(verify_us is not None and end[phase] <= verify_us <= start, "Invalid verdict timing")
        end[phase] = start + duration
        if bounds is not None:
            check(end[phase] <= bounds[phase], "Interval outside its phase")
        if op in outside:
            measures[phase+"_"+("candidate" if op == outside[0] else "offer")] += duration
        if op == "read_gap":
            measures["gap"] += duration
        measures[phase] += duration
    return measures


def inspect(path, ref):
    stats = verify_ticks(path, ref, split=True)
    check(stats["mode"] == 3 and stats["discarded"] == 1 and stats["accepted"] == [10],
          "Expected one rotation and ten fresh approvals")
    stats["prior_files"] = isolation(path)
    check_changes(path, ref)
    files = set()
    for change in (1,2):
        name = f"cost_{FIRST_KEY}_change{change}.tsv"
        files.add(name)
        operations(read(path/name), FIRST_KEY, change=change)
    active = {}
    samples = []
    locked = []
    events = [event(row) for row in read(path/"worker_10.tsv")[1:-1]]
    for i, (op, _, gen, slot, role, value) in enumerate(events):
        if op == "grant":
            active[slot] = role
        if op not in ("verify", "discard"):
            continue
        key = f"{gen}_{slot}_{role}"
        name = f"cost_{key}.tsv"
        files.add(name)
        bounds = dict(before=events[i+2][-1], outside=events[i+3][-1], after=events[i+5][-1])
        sample = operations(read(path/name), key, other=active.get(0), bounds=bounds, verify_us=value)
        del active[slot]
        if op == "verify":
            samples.append(sample)
            locked.append(bounds["before"] + bounds["after"])
    check(len(files) == 13 and files == {p.name for p in path.glob("cost_*.tsv")},
          "Unmatched sample files")
    check(len(locked) == 10 and median(locked) == stats["total_locked_median_us"], "Wrong cohort")
    stats["outside_median_us"] = stats.pop("payload_median_us")
    stats["locked_us"] = sum(locked)
    stats["changed_marks_refused"] = 2
    for op in ("outside_candidate","outside_offer","after_candidate","after_offer","gap"):
        stats[op+"_median_us"] = median(s[op] for s in samples)
    stats["repeat_total_us"] = sum(s["after_candidate"] + s["after_offer"] for s in samples)
    return stats


def decision_times(events):
    """Include the released interval and reacquisition, exclude fault handshakes."""
    durations = []
    for i, row in enumerate(events):
        if row[0] != "verify":
            continue
        parts = events[i+2:i+6]
        check([p[0] for p in parts] == ["before","payload","wait","after"] and
              all(p[2:5] == row[2:5] and p[-1] >= 0 for p in parts),
              "Missing decision interval")
        durations.append(sum(p[-1] for p in parts))
    check(len(durations) == 10, "Incomplete clean sample")
    return dict(decision_median_us=median(durations), decision_max_us=max(durations))


def compare(reference, old_path, new_path):
    old, new = baseline(old_path, reference), inspect(new_path, reference)
    check(old["build"] == new["build"], "Different terminal builds")
    for stats, path in ((old,old_path),(new,new_path)):
        stats.update(decision_times([event(row) for row in read(path/"worker_10.tsv")[1:-1]]))
    result = {}
    for field in ("hold_median_us","hold_max_us","total_locked_median_us","locked_us",
                  "reacquire_median_us","reacquire_max_us","decision_median_us","decision_max_us"):
        result[field] = dict(before=old[field], after=new[field],
                             change_pct=round(100*(new[field]/old[field]-1),2) if old[field] else None)
    return dict(measured=new, comparison=result)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    for arg in ("reference","previous","run"):
        cli.add_argument(arg, type=Path)
    args = cli.parse_args()
    print(json.dumps(compare(references(args.reference),args.previous,args.run), indent=2))
