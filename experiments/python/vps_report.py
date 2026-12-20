"""Verify TradeScopeVpsProbe heartbeats without exporting private terminal data."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import re

TAG = "TSVPS1|"
EXPECTED = 9


def parse(line):
    record = line.split(TAG, 1)[1].strip().split("|")
    if len(record) != 15 or not re.fullmatch(r"\d+-\d+", record[0]):
        raise ValueError("Invalid probe record")
    run, index, kind, *fields = record
    if not all(f.isascii() and f.isdecimal() for f in [index, *fields]):
        raise ValueError("Invalid counter")
    if kind not in ("start", "pulse", "end", "stop"):
        raise ValueError("Unknown record")
    return run, int(index), (kind, *map(int, fields))


def summarize(records):
    groups = defaultdict(dict)
    duplicates, conflicts = defaultdict(int), defaultdict(int)
    malformed = 0
    for line in records:
        if TAG not in line:
            continue
        try:
            key, index, values = parse(line)
        except ValueError:
            malformed += 1
            continue
        if index in groups[key]:
            if groups[key][index] != values:
                conflicts[key] += 1
            else:
                duplicates[key] += 1
        else:
            groups[key][index] = values

    sessions = []
    for key, group in groups.items():
        rows = [group[i] for i in sorted(group)]
        kinds = [r[0] for r in rows]
        builds = {r[1] for r in rows}
        remote = all(r[2] == 1 for r in rows)
        gaps = sorted(set(range(EXPECTED)) - set(group))
        monotonic = all(a[3] < b[3] and all(a[i] <= b[i] for i in range(6, 12))
                        for a, b in zip(rows, rows[1:]))
        final = rows[-1]
        valid = (remote and len(builds) == 1 and not conflicts[key] and monotonic
                 and not gaps and kinds == ["start"] + ["pulse"]*7 + ["end"]
                 and rows[0][3] == 0 and final[3] >= 120000
                 and all(r[4] in (0, 1) and r[5] in (0, 1) and r[10]+r[11] <= r[9]
                         for r in rows))
        sessions.append(dict(builds=sorted(builds), vps=remote, unique=len(rows),
                             missing=gaps, duplicates=duplicates[key], conflicts=conflicts[key],
                             last=kinds[-1], elapsed_ms=final[3], complete=valid,
                             connected=sum(r[4] for r in rows), cached_quotes=sum(r[5] for r in rows),
                             calls=final[6], max_timer_gap_ms=final[7], ticks=final[8],
                             transactions=final[9], requests=final[10], deals=final[11],
                             memory_mb=max(r[12] for r in rows)))
    return dict(sessions=sessions, malformed=malformed,
                complete=bool(sessions) and not malformed and all(s["complete"] for s in sessions))


def logs(paths):
    for path in paths:
        with path.open(encoding="utf-16-le", errors="replace") as stream:
            yield from stream


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", nargs="+", type=Path)
    print(json.dumps(summarize(logs(parser.parse_args().logs)), indent=2))
