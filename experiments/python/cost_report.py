"""WARM-14. Match each timed operation to the admitted role and its two gate intervals."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
from statistics import median

from integrity_report import inspect as verify_ticks
from recover_report import event, seal
from stage_report import check, read, references

ROUND = ["guards", "read_epoch", "read_queue"]
ADMIT = ["guards", "leader", "missing_blocked", "read_epoch", "read_queue"]


def isolation(path, *, journal=False):
    roles = 12 if journal else 11
    report = json.loads((path/"isolation.json").read_text(encoding="ascii"))
    check(report["session"] == path.name and re.fullmatch(r"Warm\d{14}", path.name)
          and re.fullmatch(r"TS[0-9a-f]{20}", report["program"])
          and re.fullmatch(r"[A-F0-9]{64}", report["binary"]), "Unknown trial")
    for field in ("prior", "charts", "profiles", "experts", "archivedCharts", "changed",
                  "unexpected", "exitCode"):
        check(type(report[field]) is int and report[field] >= 0, "Invalid inventory")
    check(report["prior"] >= report["charts"] >= report["profiles"] > 0
          and report["experts"] > 0 and report["archivedCharts"] == roles
          and report["changed"] == report["unexpected"] == report["exitCode"] == 0,
          "Isolation not established")
    context = (path/"ready_0.txt").read_text().split(":")[0]
    watch = (path/"attached_0.txt").read_text().split("|")[0].split(":")[-1]
    check(re.fullmatch(r"[A-F0-9]{64}", watch), "Bad symbol-list digest")
    for stage in ("attached", "detached"):
        names = {f"{stage}_{r}.txt" for r in range(roles)
                 if not (journal and stage=="detached" and r==10)}
        check(names == {p.name for p in path.glob(stage+"_*.txt")}, "Wrong set of roles")
        for role in range(roles):
            key = "lastsafe_10" if journal and stage=="detached" and role==10 else f"{stage}_{role}"
            body = f"{context}:{key}:{path.name}:{report['program']}:{watch}"
            check((path/(key+".txt")).read_text().strip() == seal(body),
                  "Role, session, program or symbol list changed")
    return report["prior"]


def measure(rows, tag, slot, other, bounds, verify_us):
    candidate = "read_candidate_"+tag
    offer = "read_offer_"+tag
    before = ROUND + [f"slot_{slot}", candidate] + ADMIT
    # Slot 0 can be busy, or available without a candidate, before inspecting slot 1.
    if slot == 1 and other is not None:
        probe = ["slot_0"]
        if len(rows) == 27:
            probe.append(f"missing_candidate_1_0_{other}")
        before = ROUND + probe + before[len(ROUND):]
    after = [offer] + ROUND + [f"slot_{slot}"] + ADMIT + [
        candidate, "write_verified_"+tag, "log_verify", "log_accept", "write_queue"]
    expected = [("before", name) for name in before] + [("after", name) for name in after]
    check(len(rows) == len(expected), "Wrong operation count")
    end = Counter()
    groups = Counter()
    digest_us = 0
    for row, (phase, op) in zip(rows, expected):
        check(len(row) == 6 and row[:3] == [tag, phase, op], "Wrong timed operation")
        start, duration, digest = map(int, row[3:])
        check(end[phase] <= start and 0 <= digest <= duration and
              start+duration <= bounds[phase], "Overlapping or impossible timing")
        if op == "log_verify":
            check(end[phase] <= verify_us <= start, "Verification boundary mismatch")
        if not op.startswith(("read_", "write_")):
            check(not digest, "Unexpected digest cost")
        end[phase] = start + duration
        digest_us += digest
        if op == candidate:
            group = "first_candidate" if phase == "before" else "repeat_candidate"
        elif op == offer:
            group = "offer"
        elif op.startswith(("read_", "missing_")):
            group = "other_reads"
        elif op.startswith("write_"):
            group = "queue_write" if op == "write_queue" else "verdict_write"
        elif op.startswith("log_"):
            group = "logging"
        else:
            group = "locks"
        groups[group] += duration
    groups["unattributed"] = sum(bounds.values()) - sum(groups.values())
    return groups, digest_us


def inspect(path, ref):
    stats = verify_ticks(path, ref, split=True)
    check(stats["mode"] == 0 and stats["accepted"] == [10], "Expected clean split run")
    stats["prior_files"] = isolation(path)
    samples, digests, files = [], [], set()
    active = {}
    events = [event(row) for row in read(path/"worker_10.tsv")[1:-1]]
    for i, (op, _, gen, slot, role, value) in enumerate(events):
        if op == "grant":
            active[slot] = role
        if op != "verify":
            continue
        tag = f"{gen}_{slot}_{role}"
        name = f"cost_{tag}.tsv"
        files.add(name)
        bounds = {"before":events[i+2][-1], "after":events[i+5][-1]}
        sample, digest = measure(read(path/name), tag, slot, active.get(0), bounds, value)
        samples.append(sample)
        digests.append(digest)
        del active[slot]
    check(len(files) == 10 and files == {p.name for p in path.glob("cost_*.tsv")},
          "Unmatched measurements")
    totals = sum(samples, Counter())
    locked = sum(totals.values())
    check(locked > 0, "No valid timing")
    stats["locked_us"] = locked
    stats["operation_total_us"] = dict(totals)
    stats["operation_median_us"] = {key:median(s[key] for s in samples) for key in totals}
    stats["digest_subset_us"] = sum(digests)
    stats["first_reads_pct"] = round(100*(totals["first_candidate"]+totals["offer"])/locked, 2)
    return stats


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("reference", type=Path)
    cli.add_argument("run", type=Path)
    args = cli.parse_args()
    print(json.dumps(inspect(args.run, references(args.reference)), indent=2))
