"""Reconcile LoopbackProbe's local request trace, tick replay and SQLite receipts."""
import argparse
from collections import defaultdict
from contextlib import closing
import json
from pathlib import Path
import sqlite3

from load_report import SPAN, cpu_stats, rows, stats, role_stats


def reconcile(trace, receipts):
    attempts = defaultdict(list)
    for t, body, ordinal, status, error, us, ack in trace:
        if int(t) < 0:
            continue
        mode, ident, count = body.split(":")
        seq = int(ident)
        group = attempts[seq]
        if (len(group)+1 != int(ordinal) or (group and group[-1]["ack"])
                or (group and group[0]["body"] != body)):
            raise ValueError("Inconsistent retry")
        group.append(dict(body=body, start=int(t), mode=mode, count=int(count), us=int(us),
                          status=int(status), error=int(error), ack=ack == "true"))
    if not attempts or list(attempts) != list(range(1, len(attempts)+1)):
        raise ValueError("Missing sequence")
    sent = {i: group[0]["body"] for i, group in attempts.items()}
    final = [group[-1] for group in attempts.values()]
    samples = [v for group in attempts.values() for v in group if v["mode"] == "sample"]
    counts = [v["count"] for v in final]
    return dict(unique=len(attempts), requests=sum(map(len, attempts.values())),
                acknowledged=sum(v["ack"] for v in final), exact=sent == receipts,
                monotonic=counts == sorted(counts), ticks=counts[-1],
                sample_count=len(samples), sample_failures=sum(not v["ack"] for v in samples),
                sample_us=stats(v["us"] for v in samples),
                heartbeat=final[-1]["mode"] == "heartbeat" and final[-1]["ack"],
                faults=[group for group in attempts.values() if group[0]["mode"] != "sample"])


def report(folder, cpu, database, previous, *, split=False):
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        receipts = dict(db.execute("SELECT seq,body FROM receipts"))
    trace = list(rows(folder / "http.tsv"))
    result = reconcile(trace, receipts)
    cpu_rows = [tuple(map(int, r)) for r in list(rows(cpu))[1:]]
    samples = defaultdict(list)
    builds = set()
    for role in range(10):
        stream = list(rows(folder / f"load_{role}.tsv"))
        if stream[0][:2] != ["ready", str(role)] or stream[-1][0] != "end":
            raise ValueError(f"Unfinished role {role}")
        builds.add(int(stream[0][3]))
        for row in stream[1:-1]:
            if row[0] != "sample" or len(row) != 10:
                raise ValueError("Malformed sample")
            samples[role, int(row[1])].append(tuple(map(int, row[1:])))
    if len(builds) != 1:
        raise ValueError("Mixed builds")
    result["build"] = builds.pop()
    ref, ticks = defaultdict(list), defaultdict(list)
    for row in rows(previous):
        if row[0] == "1":
            ref[row[1]].append(row[2:])
    for row in rows(folder / "replay.tsv"):
        ticks[int(row[0]), row[1]].append(row[2:])
    phases = []
    worker_end = 9 if split else 10
    for i in range(3):
        data = cpu_stats([r for r in cpu_rows if r[0] // SPAN == i])
        roles = [role_stats(samples[j, i], j, i) for j in range(10)]
        data.update(control=roles[0], probe=roles[1],
                    errors=sum(r["errors"] for r in roles),
                    offline=sum(r["offline"] for r in roles),
                    worker_calls=sum(r["n"] for r in roles[2:worker_end]),
                    worker_gaps=sum(r["double_period"] for r in roles[2:worker_end]),
                    failures=sum(r[6] != "true" for r in trace if int(r[0]) // SPAN == i),
                    calls_us=stats(int(r[5]) for r in trace if int(r[0]) // SPAN == i),
                    replay_matches=set(ref) == {"0", "1"} and
                    all(ticks[i, symbol] == stream for symbol, stream in ref.items()))
        if split:
            data["sender"] = roles[9]
        phases.append(data)
    result["phases"] = phases
    groups = {"control": [0], "probe": [1], "workers": range(2, worker_end)}
    if split:
        groups["sender"] = [9]
    for name, ids in groups.items():
        for suffix, phases_used in (("", range(3)), ("_drain" if split else "_faults", [3])):
            values = [r for j in ids for i in phases_used for r in samples[j, i]]
            period = 250000 if name == "probe" else 100000
            result[name+suffix] = dict(n=len(values), work_us=stats(r[3] for r in values),
                interval_us=stats(r[2] for r in values if r[2]),
                late_us=stats(max(0, r[2]-period) for r in values if r[2]),
                errors=sum(r[5] for r in values), disconnected=sum(not r[7] for r in values))
    result["tick_balance"] = result["ticks"] == sum(map(len, ticks.values())) == sum(
        p["probe"]["records"] for p in phases)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("folder", "cpu", "database", "previous"):
        parser.add_argument(name, type=Path)
    print(json.dumps(report(**vars(parser.parse_args())), indent=2))
