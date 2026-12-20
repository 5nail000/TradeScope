"""TICKS-08. A separate checkpoint for each disposable, single-writer tick journal."""
from contextlib import closing
from dataclasses import replace
from hashlib import sha256
from struct import Struct

from integrity_report import digest
from stage_report import check
from tick_journal_report import pages, parse_rows
from tick_late import BOUNDARY, check_pages, differences, evidence, groups, prefix, tail
from tick_parallel import MID
from tick_recovery import COMPLETE_SIZE, FIRST, PERIODS, connect, expected, header, store, verify
from tick_windows import TickWindow

OPEN, PLANNED, DONE = range(3)
LAYOUT = Struct(">4sB32s32s32s")
EMPTY = bytes(32)


def extend(seq, seal, bodies):
    for body in bodies:
        seq += 1
        seal = digest(f"{seal}|{seq}|{body}".encode())
    return seq, seal


def pack(src, stage, initial, final=EMPTY):
    body = LAYOUT.pack(b"TK08", stage, sha256(header(src).encode()).digest(), initial, final)
    return body + sha256(body).digest()


def read_mark(db, src):
    rows = db.execute("SELECT id,value FROM witness").fetchall()
    check(len(rows) == 1 and rows[0][0] == 1, "Missing witness")
    raw = rows[0][1]
    check(type(raw) is bytes and len(raw) == LAYOUT.size+32, "Invalid witness length")
    _, stage, _, initial, final = LAYOUT.unpack(raw[:-32])
    check(stage in (OPEN, PLANNED, DONE) and initial != EMPTY and
          (stage == OPEN) == (final == EMPTY) and raw == pack(src, stage, initial, final),
          "Wrong witness, assignment or checksum")
    return stage, initial, final


def enroll(path, before):
    """Only during trusted capture, independently of the SQLite journal contents."""
    groups(before)
    count, seal = extend(0, "", prefix(before))
    check(count == MID, "Unexpected prefix size")
    path.touch(exist_ok=False)
    with closing(connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE witness(id INTEGER PRIMARY KEY CHECK(id=1), value BLOB NOT NULL)")
        db.execute("INSERT INTO witness VALUES(1,?)", (pack(before, OPEN, bytes.fromhex(seal)),))


def advance(db, src, previous, initial, final):
    # Compare-and-swap only. A missing or newer mark must never be recreated.
    with db:
        old = pack(src, previous, initial, EMPTY if previous == OPEN else final)
        updated = db.execute("UPDATE witness SET value=? WHERE id=1 AND value=?",
                             (pack(src, previous+1, initial, final), old))
        check(updated.rowcount == 1, "Stale witness")


def reconstruct(db, current, initial, *, reader=pages):
    """Only assignment metadata comes from current. Derive old rows from both schedules."""
    states = [TickWindow(FIRST) for _ in PERIODS]
    schedule = expected(True)
    for seq, body in reader(db):
        if seq == 1:
            check(body == header(current), "Wrong journal binding")
        elif seq <= MID:
            label, payload = body.rsplit("|", 1)
            check(label == next(schedule), "Wrong checkpoint schedule")
            mode, left, right, _, _ = label.split("|")
            states[int(mode)].push(int(left), int(right), parse_rows(payload))
    check(seq in (MID, COMPLETE_SIZE), "Unsupported journal boundary")
    check(db.execute("SELECT hash FROM pages WHERE seq=?", (MID,)).fetchone() ==
          (initial.hex().upper(),), "Independent prefix mismatch")
    rows = tuple(states[0].ticks(committed=True))
    check(all(s.seen == s.confirmed == BOUNDARY and tuple(s.ticks(committed=True)) == rows
              for s in states), "Inconsistent schedules")
    return seq, replace(current, rows=rows, reference=rows)


def resume_checked(path, witness, current, hook=None):
    """Reconstruct without a previous snapshot argument. No output before both commits."""
    with closing(connect(witness)) as mark, closing(connect(path)) as db:
        with db:
            db.execute("BEGIN IMMEDIATE")
            stage, initial, final = read_mark(mark, current)
            seq, before = reconstruct(db, current, initial)
            check(not (stage == DONE and seq == MID), "Journal rollback")
            check(not (stage == OPEN and seq == COMPLETE_SIZE), "Unplanned completed journal")
            changes = differences(before, current)
            last, end = extend(MID, initial.hex().upper(), tail(current))
            check(last == COMPLETE_SIZE, "Unexpected final size")
            wanted = bytes.fromhex(end)
            if seq == MID:
                check_pages(db, before, current, False)
            if stage == OPEN:
                advance(mark, current, OPEN, initial, wanted)
                stage, final = PLANNED, wanted
                if hook:
                    hook("planned")
            check(final == wanted, "Different planned continuation")
            if seq == MID:
                store(db, MID, initial.hex().upper(), tail(current))
                if hook:
                    hook("writing")
            evidence(db, before, current, changes)
        if hook:
            hook("pages")
        with db:
            db.execute("BEGIN IMMEDIATE")
            evidence(db, before, current, changes)
            check(db.execute("SELECT seq,hash FROM head").fetchall() == [(COMPLETE_SIZE, end)],
                  "Missing final checkpoint")
            result = verify(path, current)
            check(result["status"] == ("conflict" if changes else "verified"), "Unsafe status")
            if stage == PLANNED:
                advance(mark, current, PLANNED, initial, final)
            check(read_mark(mark, current) == (DONE, initial, final), "Unconfirmed witness")
            if hook:
                hook("done")
    return before, result
