"""TICKS-03. Offline replay from WARM-22 into independent, disposable tick journals."""
from bisect import bisect_left, bisect_right
from contextlib import closing
from dataclasses import dataclass
from decimal import DecimalException
from itertools import zip_longest
from pathlib import Path
import sqlite3

from grant_journal import Catalog
from integrity_report import FIRST, LAST, digest, serialize
from journal_report import ledger
from stage_report import check
from tick_journal_report import pages, parse_rows
from tick_windows import TickWindow

PERIODS = (250, 1000)
OVERLAP = 2000
CUT = FIRST + 149999
PREFIX_SIZE = 1 + sum((CUT-FIRST+1)//step for step in PERIODS)
COMPLETE_SIZE = 1 + sum((LAST-FIRST+1)//step for step in PERIODS) + 2*len(PERIODS)


@dataclass(frozen=True)
class Source:
    role: int
    symbol: str
    assignment: str
    rows: tuple
    reference: tuple


def released(events, head, catalog):
    """Only final-generation release events following verified verdicts qualify."""
    ledger(events, head, catalog)
    result = {}
    for _, body in events:
        parts = body.split("|", 1)[0].split(":")
        if parts[3] == "release":
            g, s, r, actor, token = map(int, parts[4:9])
            check(g == 2 and actor == 11 and r not in result, "Invalid release")
            result[r] = (f"{g}_{s}_{r}", token)
    check(result.keys() == set(range(10)), "Incomplete generation")
    return result


def sources(folder, ref):
    """The caller first checks the complete WARM-22 archive with repair_report."""
    context = (folder/"ready_0.txt").read_text().split(":")[0]
    catalog = Catalog(context, tuple(ref), tuple(map(len, ref.values())),
                      tuple(digest(serialize(v)) for v in ref.values()))
    uri = (folder/"grants.sqlite").resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.execute("BEGIN")
        events = db.execute("SELECT seq,body FROM events ORDER BY seq").fetchall()
        head = db.execute("SELECT * FROM head").fetchall()
    chosen = released(events, head, catalog)
    for role, symbol in enumerate(ref):
        tag, token = chosen[role]
        data = (folder/f"data_{tag}.tsv").read_bytes()
        check(data == serialize(ref[symbol]), "Released bytes changed")
        lines = data.decode("ascii").splitlines()
        rows = tuple(parse_rows(";".join(line.replace("\t", ",") for line in lines)))
        reference = tuple((int(row[0]), *row[1:]) for row in ref[symbol])
        check(rows == reference and FIRST <= rows[0][0] <= rows[-1][0] <= LAST
              and all(a[0] <= b[0] for a, b in zip(rows, rows[1:])), "Bad tick source")
        binding = f"TICKS-03|{catalog.scope.assignment}|{head[0][2]}|{symbol}|{tag}|{token}"
        yield Source(role, symbol, digest(binding.encode()), rows, reference)


def header(src):
    binding = f"{src.assignment}|{src.role}|{src.symbol}|250,1000,2000"
    return f"v1|{digest(binding.encode())}|{FIRST}|{LAST}"


def windows(start, stop):
    """Inclusive windows. Both schedules start on the same aligned checkpoint."""
    check((start-FIRST) % 1000 == (stop-FIRST+1) % 1000 == 0 and start <= stop,
          "Unaligned phase")
    for right in range(start+249, stop+1, 250):
        for mode, step in enumerate(PERIODS):
            if (right-FIRST+1) % step == 0:
                yield mode, max(FIRST, right-step-OVERLAP), right


def encode(rows):
    return ";".join(",".join(map(str, row)) for row in rows) or "-"


def records(src, phase, cursor, omit=None):
    check(phase in (0, 1) and cursor == (FIRST-1 if phase == 0 else CUT), "Wrong resume cursor")
    check(omit is None or (phase == 0 and 0 <= omit < len(src.rows)
                           and src.rows[omit][0] <= CUT), "Invalid late tick")
    if phase == 0:
        yield header(src)
    rows = src.rows if omit is None else src.rows[:omit] + src.rows[omit+1:]
    stamps = [r[0] for r in rows]
    for mode, lo, hi in windows(cursor+1, CUT if phase == 0 else LAST):
        batch = rows[bisect_left(stamps, lo):bisect_right(stamps, hi)]
        yield f"{mode}|{lo}|{hi}|I|{phase}|{encode(batch)}"
    if phase == 1:
        for snapshot in (src.rows, src.reference):
            payload = encode(snapshot)
            for mode in range(2):
                yield f"{mode}|{FIRST}|{LAST}|R|1|{payload}"


def store(db, seq, chain, batch):
    """One transaction per replay phase, unlike the per-page MQL5 writer."""
    for body in batch:
        seq += 1
        chain = digest(f"{chain}|{seq}|{body}".encode())
        db.execute("INSERT INTO pages VALUES(?,?,?)", (seq, body, chain))
    db.execute("REPLACE INTO head VALUES(1,?,?)", (seq, chain))


def seed(path, src, omit=None):
    # A missing file during resume must never fall back to creation.
    path.touch(exist_ok=False)
    with closing(connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE pages(seq INTEGER PRIMARY KEY,body TEXT NOT NULL,hash TEXT NOT NULL)")
        db.execute("CREATE TABLE head(id INTEGER PRIMARY KEY,seq INTEGER,hash TEXT)")
        store(db, 0, "", records(src, 0, FIRST-1, omit))


def connect(path, mode="rw"):
    return sqlite3.connect(Path(path).resolve().as_uri()+"?mode="+mode, uri=True, timeout=0)


def expected(complete):
    for phase in range(1+int(complete)):
        for mode, lo, hi in windows(FIRST if phase == 0 else CUT+1, CUT if phase == 0 else LAST):
            yield f"{mode}|{lo}|{hi}|I|{phase}"
    if complete:
        for mode in (0, 1, 0, 1):
            yield f"{mode}|{FIRST}|{LAST}|R|1"


def restore(db, src, complete, *, changes=None, reader=pages):
    """Check page hashes, assignment, coverage and exact schedule before trusting a cursor."""
    check(db.execute("SELECT COUNT(*) FROM pages WHERE typeof(body)!='text'").fetchone() == (0,),
          "Non-text page")
    stream = reader(db)
    check(next(stream) == (1, header(src)), "Wrong assignment")
    states = [TickWindow(FIRST), TickWindow(FIRST)]
    first_conflict = [None, None]
    checks = [0, 0]
    for page, required in zip_longest(stream, expected(complete)):
        check(page is not None and required is not None, "Incomplete or extra pages")
        label, payload = page[1].rsplit("|", 1)
        check(label == required, "Wrong page range or mode")
        mode, left, right, kind, phase = label.split("|")
        idx = int(mode)
        state = states[idx]
        ticks = parse_rows(payload)
        if kind == "R":
            snapshot = (src.rows, src.reference)[checks[idx]]
            check(tuple(ticks) == snapshot, "Bad reference page")
            checks[idx] += 1
        previous_count = len(state.conflicts)
        state.push(int(left), int(right), ticks)
        if changes is not None and len(state.conflicts) > previous_count:
            changes.append((idx, kind, int(right), tuple(sorted(state.conflicts)), state.confirmed))
        if state.conflicts and first_conflict[idx] is None:
            first_conflict[idx] = (kind, int(right)-FIRST)
    end = LAST if complete else CUT
    check(all(s.seen == end for s in states), "Cursor gap")
    return states, first_conflict


def resume(path, src):
    """A completed journal needs only the independent read-only verify pass."""
    with closing(connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        head = db.execute("SELECT seq,hash FROM head").fetchall()
        check(len(head) == 1, "Invalid head")
        seq, chain = head[0]
        if seq == COMPLETE_SIZE:
            return
        check(seq == PREFIX_SIZE, "Unexpected restart boundary")
        states, _ = restore(db, src, False)
        store(db, seq, chain, records(src, 1, states[0].seen))


def verify(path, src):
    with closing(connect(path, "ro")) as db:
        db.execute("BEGIN")
        states, detected = restore(db, src, True)
        seq, chain = db.execute("SELECT seq,hash FROM head").fetchone()
    modes = []
    for mode, s in enumerate(states):
        conflicts = sorted(s.conflicts)
        if not conflicts:
            check(tuple(s.ticks(committed=True)) == src.reference, "Unverified path")
        else:
            check(s.confirmed == conflicts[0]-1 and tuple(s.ticks(committed=True)) ==
                  tuple(r for r in src.reference if r[0] <= s.confirmed), "Unsafe prefix")
        modes.append(dict(period=PERIODS[mode], confirmed_ms=s.confirmed-FIRST,
                          conflicts_ms=[t-FIRST for t in conflicts], detected=detected[mode],
                          versions=[sorted(map(len, s.conflicts[t])) for t in conflicts],
                          full_ticks=None if conflicts else len(src.reference)))
    return dict(status="conflict" if any(s.conflicts for s in states) else "verified",
                pages=seq, chain=chain, modes=modes)


def recover_all(folder, inputs):
    results = {}
    for src in inputs:
        path = folder/f"{src.role}.sqlite"
        try:
            resume(path, src)
            results[src.role] = verify(path, src)
        except (sqlite3.Error, ValueError, DecimalException, OSError) as exc:
            # No readiness, fallback to warm data or reseed on failed recovery.
            results[src.role] = dict(status="blocked", reason=type(exc).__name__)
    return results
