"""Offline verification of a dedicated six-record RecoveryProbe fixture."""
import argparse
from contextlib import closing
import hashlib
import json
from pathlib import Path
import re
import sqlite3

from load_report import rows

IDS = set(range(1, 7))


def content(raw):
    body, sep, digest = raw.partition(b"|")
    if not sep or hashlib.sha256(body).hexdigest().upper().encode("ascii") != digest:
        return None
    return body


def inspect(folder):
    path = folder / "manifest.txt"
    manifest = content(path.read_bytes()) if path.is_file() else None
    valid = bool(manifest and re.fullmatch(rb"REC1:6:\d+", manifest))
    records, ok, pending, missing, damaged = {}, [], [], [], []
    for i in sorted(IDS):
        candidates = [(state, folder / f"{state}_{i}.txt") for state in ("ok", "pending")]
        found = [(s, p) for s, p in candidates if p.is_file()]
        if not found:
            missing.append(i)
            continue
        state, p = found[0]
        raw = p.read_bytes()
        if len(found) != 1 or content(raw) != f"{i}:{i*1000}:{i*10}".encode():
            damaged.append(i)
            continue
        (ok if state == "ok" else pending).append(i)
        records[i] = hashlib.sha256(raw).hexdigest()
    return dict(complete=valid and not missing and not damaged and ok+pending == sorted(IDS),
                manifest=manifest, records=records, ok=ok, pending=pending,
                missing=missing, damaged=damaged)


def receipts(path):
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True)) as db:
        return dict(db.execute("SELECT seq, body FROM receipts"))


def expected(i):
    kind = "lost" if i == 4 else "heartbeat" if i == 6 else "sample"
    return f"{kind}:{i}:{i*10}"


def reads(folder, phase):
    events = list(rows(folder / f"pass{phase}" / "run.tsv"))
    launch = int((folder / f"launch{phase}.txt").read_text(encoding="ascii"))
    if not events or events[0][:2] != ["start", str(phase)]:
        raise ValueError("Session mismatch")
    start = int(events[0][2])
    stats = []
    for r in events:
        if r[0] != "read":
            continue
        symbol = ("EURUSD", "GBPUSD")[int(r[1])]
        stats.append(dict(symbol=symbol, index=int(r[2]), from_launch_ms=int(r[3])-launch,
                          from_ready_ms=int(r[4]), us=int(r[5]), ticks=int(r[6]),
                          error=int(r[7]), synced=r[8]=="1"))
    return events, stats


def report(before, folder, database):
    prior, after = inspect(before), inspect(folder)
    planned = {i: expected(i) for i in IDS}
    previous = receipts(before / "before.sqlite")
    actual = receipts(database)
    phases, measurements, http = {}, {}, {}
    for i in (1, 2, 3):
        phases[i], measurements[i] = reads(folder, i)
        http[i] = [r for r in rows(folder / f"pass{i}" / "http.tsv") if int(r[0]) >= 0]
    marker = prior["manifest"]
    proof = hashlib.sha256(marker).hexdigest().upper() if marker else None
    checkpoints = [
        [(r[1], r[6]) for r in http[i]] for i in (2, 3)
    ]
    unchanged = bool(proof) and marker == after["manifest"] and prior["records"] == after["records"]
    starts = [int(s[0][2]) for s in phases.values()]
    verified = (
        len(set(starts)) == 3 and starts == sorted(starts)
        and prior["complete"] and after["complete"] and unchanged
        and all(["manifest", proof] in phases[i] for i in (2, 3))
        and phases[1][-1][0] == "primed" and not http[1]
        and phases[2][-1][:2] == ["interrupted", "4"]
        and any(r[:3] == ["resume", "4", "6"] for r in phases[3])
        and phases[3][-1][0] == "complete"
        and prior["ok"] == [1, 2, 3] and after["ok"] == sorted(IDS)
        and previous == {i: planned[i] for i in range(1, 5)} and actual == planned
        and checkpoints[0] == [(planned[i], "true" if i < 4 else "false") for i in range(1, 5)]
        and checkpoints[1] == [(planned[i], "true") for i in range(4, 7)]
    )
    return dict(verified=verified, unchanged=unchanged, pending_before=prior["pending"],
                pending_after=after["pending"], committed_before=len(previous),
                committed_after=len(actual), attempts=sum(map(len, http.values())),
                checks=[sum(r[0] == "-1" for r in rows(folder / f"pass{i}" / "http.tsv"))
                        for i in (1, 2, 3)], measurements=measurements)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("before", "folder", "database"):
        parser.add_argument(name, type=Path)
    print(json.dumps(report(**vars(parser.parse_args())), indent=2))
