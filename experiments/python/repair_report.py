"""WARM-22. Audit omitted signals, retries and late delivery on the saved B trace."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3

from entry_report import inspect, summary
from recover_report import event, evidence, seal
from stage_report import check, read, references


def gate_times(entries, attempts):
    """Use only the reader's own clock. Split wait at each actual callback."""
    samples = []
    for role, stream in entries.items():
        tries = iter(attempts[role])
        prev = 0
        for row in stream:
            r, g, s, seq, start, _, configured, locked, *_, done = map(int, row)
            check(role == r and prev <= start <= configured <= locked <= done, "Invalid entry")
            cursor = configured
            gaps = []
            first = True
            calls = overhead = 0
            while True:
                fields = next(tries, None)
                check(fields and len(fields) == 7, "Missing attempt")
                actor, gen, slot, callback, begin, end, ok = map(int, fields)
                check((actor, gen, slot) == (r, g, s) and ok in (0, 1)
                      and prev <= callback <= begin <= end <= locked and cursor <= begin,
                      "Wrong attempt or clock")
                if first:
                    first = False
                    if seq:
                        check(callback <= start, "Missing initial callback")
                else:
                    check(cursor <= callback, "Overlapping retry")
                    gaps.append(callback-cursor)
                calls += end-begin
                overhead += begin-max(cursor, callback)
                cursor = prev = end
                if ok:
                    break
            check(cursor == locked, "Successful lock differs from recorded entry")
            prev = done
            if seq:  # Exclude role 8 deliberately parked across the handoff.
                check(sum(gaps)+calls+overhead == locked-configured, "Unbalanced wait")
                samples.append(dict(tag=f"{g}_{s}_{r}", wait_us=locked-configured,
                                    calls_us=calls, overhead_us=overhead, retry_gaps_us=gaps))
        check(next(tries, None) is None, "Extra attempt")
    check(samples, "No measured entrances")
    retries = [s for s in samples if s["retry_gaps_us"]]
    return dict(entrances=len(samples), first_try=len(samples)-len(retries),
                attempts=sum(1+len(s["retry_gaps_us"]) for s in samples),
                wait=summary([s["wait_us"] for s in samples]),
                slowest=max(samples, key=lambda s:s["wait_us"]), retries=retries)


def markers(path, context, grants):
    expected = set()
    def values(kind, tag, count):
        key = kind+"_"+tag
        expected.add(key+".txt")
        raw = (path/(key+".txt")).read_bytes()
        body = raw.split(b"|", 1)[0].decode("ascii")
        parts = body.split(":")
        check(raw == (seal(body)+"\r\n").encode("ascii") and parts[:2] == [context, key]
              and len(parts) == count+2 and all(x.isdigit() and str(int(x)) == x for x in parts[2:]),
              "Invalid proof: "+key)
        return tuple(map(int, parts[2:]))

    delays = []
    delayed = 0
    for tag, (token, seq, grant, enter, leave, decision) in grants.items():
        issued, turn, start, skipped = values("lost", tag, 4)
        owner, later, anchor, resumed, published = values("restored", tag, 5)
        check(token == issued == owner and token <= anchor < seq and turn > 0 and later == turn+1
              and start < resumed and grant <= skipped <= published <= enter,
              "Restore not bound to the next turn and original grant")
        delays.append(resumed-start)
        if tag in ("1_0_0", "2_0_0"):
            check(values("late", tag, 1) == (1,), "Missing delayed original")
            recorded, ignored = values("ignored", tag, 2)
            check(seq == recorded and leave <= ignored <= decision, "Delay proof outside assignment")
            delayed += 1
    actual = {f.name for f in path.iterdir()
              if f.name.startswith(("lost_", "restored_", "late_", "ignored_"))}
    check(expected == actual, "Unexpected repair evidence")
    return dict(resend_us=summary(delays), delayed_refused=delayed)


def report(ref, baseline, path):
    control, measured = inspect(baseline, ref), inspect(path, ref)
    check(not list(baseline.glob("attempt_*")) and measured["build"] == control["build"],
          "Expected WARM-20 control")
    _, _, context, _, logs, readers = evidence(path, ref, integrity=True, journal=True)
    check({f.name for f in path.glob("attempt_*")} == {f"attempt_{r}.tsv" for r in range(10)},
          "Unexpected attempt records")
    gates = gate_times({r:read(path/f"entry_{r}.tsv") for r in range(10)},
                       {r:read(path/f"attempt_{r}.tsv") for r in range(10)})
    check(gates["wait"] == measured["entry"]["wait"], "Wait samples diverged")
    with closing(sqlite3.connect((path/"grants.sqlite").resolve().as_uri()+"?mode=ro", uri=True)) as db:
        events = db.execute("SELECT seq,body FROM events ORDER BY seq").fetchall()
    grants, decisions = {}, {}
    for actor in (10, 11):
        for op, time, g, s, r, _ in map(event, logs[actor][1:]):
            if op in ("grant", "verify", "fault_verdict"):
                (grants if op == "grant" else decisions)[f"{g}_{s}_{r}"] = time
    assignments = {}
    for seq, body in events:
        parts = body.split("|", 1)[0].split(":")
        if parts[3] != "enter":
            continue
        g, s, r = map(int, parts[4:7])
        tag = f"{g}_{s}_{r}"
        a = readers[g, r]
        assignments[tag] = (int(parts[8]), seq, grants[tag], a["enter"], a["leave"], decisions.get(tag))
    check(len(assignments) == 12 and assignments.keys() == grants.keys(), "Missing assignments")
    signals = markers(path, context, assignments)
    return dict(build=measured["build"], prior=measured["prior"], entries=measured["entries"],
                fresh=measured["fresh"], ticks=measured["ticks"], all_rows=measured["all_rows"],
                round_ms=measured["round_ms"], complete_ms=measured["complete_ms"],
                control_complete_ms=control["complete_ms"], signals=signals, gates=gates)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    for arg in ("reference", "baseline", "run"):
        cli.add_argument(arg, type=Path)
    args = cli.parse_args()
    print(json.dumps(report(references(args.reference), args.baseline, args.run), indent=2))
