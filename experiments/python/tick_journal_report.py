"""Independently replay the two local TickProbe journals. Never open a terminal."""
from contextlib import closing
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import sys

from tick_windows import TickWindow, points


def require(ok, message):
    if not ok:
        raise ValueError(message)


def pages(db):
    require(db.execute("PRAGMA integrity_check").fetchall() == [("ok",)], "damaged database")
    seq, chain = 0, ""
    for key, body, seal in db.execute("SELECT seq,body,hash FROM pages ORDER BY seq"):
        seq += 1
        require(key == seq, "sequence gap")
        chain = sha256(f"{chain}|{seq}|{body}".encode()).hexdigest().upper()
        require(seal == chain, "changed page")
        yield seq, body
    require(seq > 0 and db.execute("SELECT * FROM head").fetchall() == [(1, seq, chain)],
            "missing or inconsistent head")


def parse_rows(body):
    rows = []
    if body != "-":
        for line in body.split(";"):
            time, bid, ask, last, flags, size, real = line.split(",")
            require(0 < Decimal(bid) <= Decimal(ask), "bad quote")
            rows.append((int(time), bid, ask, last, flags, size, real))
    return rows


def excursions(rows, role, trial, start, point):
    if trial == "Fixture":
        return points(rows, role == 1, Decimal("100"), Decimal("0.01"))
    # Educational positions only. Entry at the first quote on the executable entry side.
    result = []
    for buy, left, right in [(True, start, start+240000), (False, start+60000, start+300000)][:2-role]:
        path = [r for r in rows if left <= r[0] < right]
        if not path:
            result.append(None)
            continue
        entry = Decimal(path[0][2 if buy else 1])
        result.append(points(path, buy, entry, point))
    return result


def read_log(folder, phase, role):
    key = f"{phase}_{role}"
    attempts = [folder/f"{key}.tsv"]
    attempts.extend(folder/f"{key}.retry{i+1}.tsv" for i in range(len(list(folder.glob(f"{key}.retry*.tsv")))))
    rows = []
    for path in attempts:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
        require(bool(lines), "empty log segment")
        segment = [line.split("\t") for line in lines]
        if rows:
            require(segment[0] == rows[0] and rows[-1][0] != "stop", "invalid continuation")
        rows.extend(segment)
    begin, stop = rows[0], rows[-1]
    require(begin[:2] == ["start", folder.name] and begin[3:5] == [str(phase), str(role)]
            and stop[0] == "stop" and stop[2] == begin[7], "wrong run or watch changed")
    require((folder/f"{phase}_{role}.done").read_text().strip() == stop[1], "incomplete run")
    return rows


def verify_role(folder, role, trial, identity):
    logs = [read_log(folder, p, role) for p in (0, 1)]
    for log in logs:
        require(log[0][2] == trial and log[0][5:] == identity, "source changed")
    require(logs[0][-1][1] == "paused", "missing first stage")
    point = None
    if trial == "Fixture":
        require(any(r[:4] == ["fixture_checks","empty","flags","rollback"] for r in logs[0]),
                "fixture controls were not executed")
    else:
        sizes = [{Decimal(r[1]) for r in log if r[0] == "point"} for log in logs]
        require(sizes[0] == sizes[1] and len(sizes[0]) == 1, "point changed or missing")
        point = next(iter(sizes[0]))
        require(point.is_finite() and point > 0, "invalid point")
    attempts = [r for log in logs for r in log if r[0] == "page"]
    accepted = [r for r in attempts if r[11] == "true"]
    resumes = [[[int(v) for v in r[1:]] for r in log if r[0] == "resume"] for log in logs]
    require(all(resumes), "resume missing")
    uri = (folder/f"{role}.sqlite").resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        history = list(pages(db))
    version, assignment, a, b = history[0][1].split("|")
    start, end = int(a), int(b)
    require(version == "v1" and len(assignment) == 64 and
            end-start+1 == (10000 if trial == "Fixture" else 300000), "wrong header")
    require(len(history) == len(accepted)+1, "page count mismatch")
    state = [TickWindow(start), TickWindow(start)]
    refs = [[], []]
    counts = [0, 0]
    split = resumes[1][0][0]
    require(1 < split < len(history), "missing restart")
    checkpoints = {1: [1, start, end] + [start-1]*4}
    for phase, log in enumerate(logs):
        require(sum(r[0]=="start" for r in log) == len(resumes[phase]), "missing cursor")
        require(sum(r[0]=="page" and r[11]=="true" for r in log) ==
                (split-1 if phase==0 else len(history)-split), "diagnostic gap")
    for (seq, raw), log in zip(history[1:], accepted, strict=True):
        mode, lo, hi, kind, phase, payload = raw.split("|")
        idx, left, right = int(mode), int(lo), int(hi)
        require(idx in (0, 1) and phase == str(int(seq > split)), "session mismatch")
        ticks = parse_rows(payload)
        require(log[1:8] == [str(seq), mode, lo, hi, str(len(ticks)), "0", "true"]
                and log[10] == str(kind=="R").lower(), "log mismatch")
        s = state[idx]
        if kind == "R":
            require((left, right, s.seen) == (start, end, end) and ticks, "bad reference")
            refs[idx].append(ticks)
        else:
            require(kind == "I" and not refs[idx] and left == max(start, s.seen-2000)
                    and s.seen < right <= end, "bad window")
            counts[idx] += 1
        s.push(left, right, ticks)
        require(s.confirmed == int(log[12]), "different conflict frontier")
        checkpoints[seq] = [seq, start, end, *(s.seen for s in state), *(s.confirmed for s in state)]
    for phase, log in enumerate(logs):
        cursor = 1 if phase==0 else split
        for r in log:
            if r[0] == "resume":
                require([int(v) for v in r[1:]] == checkpoints[cursor], "wrong persisted cursor")
            elif r[0] == "page":
                if r[11] == "true":
                    cursor += 1
                require(int(r[1]) == cursor, "unexpected cursor advance")
    require(len(refs[0]) == len(refs[1]) == 2, "missing reference")
    stable = refs[0][0] == refs[0][1] == refs[1][0] == refs[1][1]
    result = []
    for i, s in enumerate(state):
        require(len(refs[i]) == 2 and counts[i] > 0, "missing independent rereads")
        final = next(r for r in logs[1] if r[:2] == ["result", str(i)])
        require(list(map(int, final[2:])) == [sum(map(len, s.groups.values())), end,
                s.confirmed, min(s.conflicts, default=0), 2], "different final state")
        ref = refs[i][-1]
        metric = excursions(ref, role, trial, start, point)
        if not s.conflicts:
            require(s.ticks(committed=True) == refs[i][0] == ref, "wrong order or multiplicity")
        if trial == "Fixture":
            require(metric == [(50, 300), (25, 40)][role], "wrong benchmark")
            require(s.conflicts.keys() == ({7250} if role == 0 else set()), "wrong conflict")
            if role == 0:
                require(sorted(map(len, s.conflicts[7250])) == [2, 3], "lost version")
        verified = stable and not s.conflicts
        result.append(dict(period=[250, 1000][i], windows=counts[i], ticks=len(ref),
                           conflicts=len(s.conflicts), verified=verified,
                           reference_points=metric, full_points=metric if verified else None))
    require(logs[1][-1][1] == ("conflict" if any(s.conflicts for s in state) else "complete"),
            "incorrect status")
    return dict(symbol=identity[0], build=identity[1], first=start, restart_at=resumes[1][0][3]-start+1,
                extra_restarts=[r[3]-start+1 for group in resumes for r in group[1:]],
                read_errors=len(attempts)-len(accepted),
                warm_us=[int(r[5]) for log in logs for r in log if r[0]=="warm"],
                max_page_us=max(int(r[13]) for r in attempts), results=result,
                reference_agreement=stable)


def report(folder):
    sources = [read_log(folder, 0, i)[0] for i in range(3)]
    trial = sources[0][2]
    require(trial in ("Archive", "Fixture", "Live") and sources[0][5] != sources[1][5],
            "bad experiment")
    for phase in (0, 1):
        for role in range(3):
            log = read_log(folder, phase, role)
            require(log[0][2] == trial and log[0][6:] == sources[0][6:], "environment changed")
            if role == 2:
                require(log[-1][1] == "unavailable", "negative control missing")
    roles = [verify_role(folder, i, trial, sources[i][5:]) for i in (0, 1)]
    require(roles[0]["first"] == roles[1]["first"], "different symbol intervals")
    return dict(trial=trial, roles=roles)


if __name__ == "__main__":
    print(json.dumps(report(Path(sys.argv[1])), indent=2))
