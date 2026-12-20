"""Audit tagged journal lines from TradeScopeVpsFiles, independent of local dates."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

from vps_report import logs

TAG = "TSQ1|"
ENTRY = re.compile(r"(\d+-\d+)\|(before|seed)\|([123])\|(empty|intact|damaged)\|"
                   r"(\d{1,3})\|(-|[A-F0-9]{64})\|(\d+)\|1")


def checksum(run):
    marker = "TSQ1:" + run
    text = marker + "".join(f";{marker}:{i}:{i*10}" for i in range(1, 7))
    return sha256(text.encode("ascii")).hexdigest().upper()


def summarize(lines):
    sessions = {}
    malformed = duplicates = conflicts = 0
    for line in lines:
        if TAG not in line:
            continue
        match = ENTRY.fullmatch(line.split(TAG, 1)[1].strip())
        if not match:
            malformed += 1
            continue
        run, phase, slot, state, mask, digest, build = match.groups()
        records = sessions.setdefault(run, {})
        key = phase, int(slot)
        val = state, int(mask), digest, int(build)
        if key in records:
            if records[key] == val:
                duplicates += 1
            else:
                conflicts += 1
        else:
            records[key] = val

    results = []
    previous = {}
    for run, records in sessions.items():
        before = {k: v for (p, k), v in records.items() if p == "before"}
        seeds = {k: v for (p, k), v in records.items() if p == "seed"}
        builds = {v[3] for v in records.values()}
        order = list(records)
        valid = (set(before) == {1, 2, 3} and len(builds) == 1
                 and order[:3] == [("before", i) for i in (1, 2, 3)])
        observed, retained, lost, unknown = {}, [], [], []
        for i in (1, 2, 3):
            if i not in before:
                unknown.append(i)
                continue
            state, mask, digest, _ = before[i]
            if (state, mask, digest) == ("empty", 0, "-"):
                if i in previous:
                    lost.append(i)
            elif (state, mask) == ("intact", 127) and digest == previous.get(i):
                observed[i] = digest
                retained.append(i)
            else:
                unknown.append(i)
        valid = valid and not unknown
        free = [i for i in before if before[i][0] == "empty"]
        seeded = None
        if free and valid:
            slot = min(free)
            if set(seeds) == {slot} and seeds[slot][:3] == ("intact", 127, checksum(run)):
                observed[slot] = checksum(run)
                seeded = slot
            else:
                valid = False
        elif seeds:
            valid = False
        results.append(dict(builds=sorted(builds), before=len(before), retained=retained,
                            lost=lost, unknown=unknown, seeded=seeded, verified=valid))
        if valid:
            previous = observed
    complete = bool(results) and not malformed and not conflicts and all(r["verified"] for r in results)
    preserved = (not any(r["lost"] for r in results)) if complete and len(results) >= 2 else None
    return dict(sessions=results, malformed=malformed, duplicates=duplicates, conflicts=conflicts,
                evidence_complete=complete, all_preserved=preserved)


def source_lines(paths, newest_first=False):
    for path in paths:
        stream = logs([path])
        if newest_first:
            # Reverse the view, including ties. Sorting by time alone can invert the checks.
            yield from reversed([line for line in stream if TAG in line])
        else:
            yield from stream


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", nargs="+", type=Path)
    parser.add_argument("--newest-first", action="store_true", help="Reverse entries within each input file")
    args = parser.parse_args()
    print(json.dumps(summarize(source_lines(args.logs, args.newest_first)), indent=2))
