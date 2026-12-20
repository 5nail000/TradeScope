"""TICKS-09. Preserve later observations when the planned replay has changed.
One writer, disposable SQLite journal, no terminal or server.
"""
from contextlib import closing, contextmanager
from contextvars import ContextVar
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
import sqlite3

from stage_report import check
from tick_journal_report import pages, parse_rows
from tick_late import BOUNDARY, check_pages, differences, evidence, groups, tail
from tick_parallel import MID
from tick_recovery import COMPLETE_SIZE, FIRST, LAST, connect, encode, header
from tick_windows import TickWindow
from tick_witness import DONE, PLANNED, extend, read_mark, reconstruct, resume_checked


# TICKS-17. Only the opt-in flag is contextual. No page data leaves the read phase.
reuse_pages = ContextVar("reuse_pages", default=False)


@contextmanager
def _read_phase(db):
    if not reuse_pages.get():
        yield pages
        return
    check(db.in_transaction, "No active transaction")
    changes = db.total_changes
    # Exhaust the iterator, including the final head check, before reusing any row.
    rows = tuple(pages(db))

    def replay(connection):
        check(rows is not None and connection is db and db.in_transaction
              and db.total_changes == changes, "Expired or foreign page snapshot")
        for i in range(len(rows)):
            if rows is None:
                raise ValueError("Expired page iterator")
            yield rows[i]

    # collect owns this fresh connection. Do not allow a transaction switch,
    # a write or an attachment change while its checked pages are in use.
    allowed = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION}
    db.set_authorizer(lambda action, *_: sqlite3.SQLITE_OK if action in allowed else sqlite3.SQLITE_DENY)
    try:
        yield replay
    finally:
        rows = None
        db.set_authorizer(None)


def attach(db, witness):
    uri = Path(witness).resolve().as_uri()+"?mode=rw"
    db.execute("ATTACH DATABASE ? AS guard", (uri,))
    for name in ("main", "guard"):
        check(db.execute(f"PRAGMA {name}.journal_mode").fetchone() == ("delete",),
              "Unexpected fixture mode")
        db.execute(f"PRAGMA {name}.synchronous=FULL")


def prepare(path, witness):
    """Fixture provision only. A missing version table must not be silently recreated."""
    with closing(connect(path)) as db, db:
        attach(db, witness)
        db.execute("BEGIN IMMEDIATE")
        check(db.execute("SELECT seq FROM head").fetchall() == [(MID,)], "Expected checkpoint")
        db.execute("CREATE TABLE arrivals(n INTEGER PRIMARY KEY, body TEXT NOT NULL, seal BLOB NOT NULL)")
        db.execute("CREATE TABLE guard.arrival_head(id INTEGER PRIMARY KEY CHECK(id=1), n INTEGER, seal BLOB)")
        db.execute("INSERT INTO guard.arrival_head VALUES(1,0,NULL)")


def snapshot(src, body):
    rows = tuple(parse_rows(body))
    check(encode(rows) == body, "Noncanonical history")
    result = replace(src, rows=rows, reference=rows)
    groups(result)
    return result


def planned_hash(src, initial):
    count, mark = extend(MID, initial.hex().upper(), tail(src))
    check(count == COMPLETE_SIZE, "Unexpected continuation size")
    return bytes.fromhex(mark)


def saved_plan(db, src, before, initial, final, *, reader=pages):
    # The last full reference page alone is not sufficient. Revalidate every page
    # and both schedules against the independently recorded plan.
    body = db.execute("SELECT body FROM pages WHERE seq=?", (COMPLETE_SIZE,)).fetchone()[0]
    saved = snapshot(src, body.rsplit("|", 1)[-1])
    check(planned_hash(saved, initial) == final, "Different committed plan")
    evidence(db, before, saved, differences(before, saved), reader=reader)
    return saved


def seal(previous, n, body):
    return sha256(previous+n.to_bytes(8, "big")+body.encode()).digest()


class ChangedArrival(ValueError):
    def __init__(self, number):
        super().__init__("Changed arrival")
        self.number = number


def histories(db, src, initial, final, append, boundary=None):
    root = sha256(b"TICKS-09"+header(src).encode()+initial+final).digest()
    chain = root
    result = []
    seals = []
    for n, body, value in db.execute("SELECT n,body,seal FROM arrivals ORDER BY n"):
        check(n == len(result)+1 and type(body) is str, "Missing arrival")
        chain = seal(chain, n, body)
        if value != chain:
            raise ChangedArrival(n)
        result.append(snapshot(src, body))
        seals.append(chain)
    count = len(result)
    check(db.execute("SELECT * FROM guard.arrival_head").fetchall() == [(1, count, chain if count else None)],
          "Wrong arrival head")
    if boundary is not None:
        previous, target = boundary
        check(append and result and result[-1].rows != src.rows
              and previous.binding == target.binding == header(src)
              and (previous.count, previous.seal) == (count, chain)
              and target.count == count+1, "Unexpected reserved prefix")
    if append and (not result or result[-1].rows != src.rows):
        body = encode(src.rows)
        check(snapshot(src, body) == src, "Unexpected observation")
        chain = seal(chain, count+1, body)
        if boundary is not None:
            check(chain == target.seal, "Unexpected reserved continuation")
        db.execute("INSERT INTO arrivals VALUES(?,?,?)", (count+1, body, chain))
        db.execute("UPDATE guard.arrival_head SET n=?,seal=? WHERE id=1", (count+1, chain))
        if boundary is not None:
            check(db.execute("SELECT body,seal FROM arrivals WHERE n=?", (count+1,)).fetchall()
                  == [(body, chain)] and db.execute("SELECT * FROM guard.arrival_head").fetchall()
                  == [(1, count+1, chain)], "Reserved write mismatch")
        result.append(src)
        seals.append(chain)
    return result, tuple(seals)


def collect(path, witness, current, *, append, hook=None, boundary=None):
    groups(current)
    with closing(connect(witness, "ro")) as mark, closing(connect(path)) as db, db:
        attach(db, witness)
        db.execute("BEGIN IMMEDIATE")
        stage, initial, final = read_mark(mark, current)
        check(stage in (PLANNED, DONE), "Missing plan")
        with _read_phase(db) as reader:
            seq, before = reconstruct(db, current, initial, reader=reader)
            if seq == MID:
                check(stage == PLANNED, "Journal rollback")
                check_pages(db, before, current, False, reader=reader)
                planned = None
            else:
                planned = saved_plan(db, current, before, initial, final, reader=reader)
        if boundary is not None:
            check(stage == DONE and planned is not None, "Unfinished original plan")
        later, seals = histories(db, current, initial, final, append, boundary)
        if hook:
            hook("recording")
        check(later and later[-1].rows == current.rows, "Newest observation unavailable")
        if planned is None:
            planned = next((s for s in later if planned_hash(s, initial) == final), None)
        return stage, before, planned, later, seals


def observe(path, witness, current, hook=None):
    """Only the combined evidence can give the final status. Never return an older verdict."""
    stage, before, planned, later, _ = collect(path, witness, current, append=True, hook=hook)
    if hook:
        hook("recorded")
    if stage == PLANNED and planned is not None:
        resume_checked(path, witness, planned)
        if hook:
            hook("completed")
    _, verdict = read_view(path, witness, current)
    return verdict


def read_view(path, witness, current):
    """Rebuild the combined tick window and its verdict in one checked read."""
    state, verdict, _ = sealed_view(path, witness, current)
    return state, verdict


def sealed_view(path, witness, current):
    """Keep the checked arrival seals and the metrics input in the same snapshot."""
    stage, before, planned, later, seals = collect(path, witness, current, append=False)
    state = TickWindow(FIRST)
    state.push(FIRST, BOUNDARY, before.rows)
    if planned is not None:
        state.push(FIRST, LAST, planned.rows)
    for src in later:
        state.push(FIRST, LAST, src.rows)
    unresolved = stage != DONE or planned is None
    status = "missing_plan" if unresolved else "conflict" if state.conflicts else "verified"
    return state, dict(status=status, arrivals=len(later), conflicts=state.conflicts,
                       confirmed=None if unresolved else state.confirmed,
                       full_ticks=len(state.ticks(committed=True)) if status == "verified" else None), seals
