"""TICKS-14. Cold replay from three paths. No fixture data or imported test cases."""
from contextlib import closing
from decimal import DecimalException
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import sys

from tick_anchor_store import StaleHead, _load, load
from tick_anchors import Anchor, DifferentBranch, read_anchored
from tick_intent import _plan, reserve, resume
from tick_recovery import Source, connect, encode, header
from tick_versions import reuse_pages, snapshot


class MissingPackage(ValueError):
    pass


class InvalidPackage(ValueError):
    pass


def pack(base, count, batch):
    body = json.dumps([1, base.role, base.symbol, base.assignment, count,
                       [encode(src.rows) for src in batch]], separators=(",", ":")).encode()
    return sha256(body).digest() + body


def unpack(raw):
    if type(raw) is not bytes or sha256(raw[32:]).digest() != raw[:32]:
        raise InvalidPackage()
    try:
        version, role, symbol, assignment, count, bodies = json.loads(raw[32:])
        if (type(version) is not int or version != 1 or type(role) is not int
                or type(symbol) is not str or type(assignment) is not str
                or type(count) is not int or not 1 <= count < 2**63
                or type(bodies) is not list or not bodies or any(type(b) is not str for b in bodies)):
            raise InvalidPackage()
        template = Source(role, symbol, assignment, (), ())
        batch = tuple(snapshot(template, body) for body in bodies)
        if pack(template, count, batch) != raw:
            raise InvalidPackage()
        return template, count, batch
    except (ValueError, TypeError, DecimalException) as exc:
        raise InvalidPackage() from exc


def _read(store):
    with closing(connect(store)) as db, db:
        db.execute("BEGIN")
        head = _load(db)
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='package'").fetchone():
            raise MissingPackage()
        rows = db.execute("SELECT id,body FROM package").fetchall()
        if len(rows) != 1 or rows[0][0] != 1:
            raise MissingPackage()
        return head, rows[0][1]


def stage_batch(store, journal, expected, continuation, hook=None):
    """Atomically bind one latest packet to a reservation. Never repair on implicit retry."""
    batch = tuple(continuation)
    raw = pack(journal[2], expected.anchor.count, batch)

    def persist(db):
        db.execute("CREATE TABLE IF NOT EXISTS package(id INTEGER PRIMARY KEY CHECK(id=1), "
                   "body BLOB NOT NULL)")
        db.execute("INSERT OR REPLACE INTO package VALUES(1,?)", (raw,))
        if hook:
            hook("packet_written")

    pending = reserve(store, journal, expected, batch, stage=persist)
    if _read(store) != (pending, raw):
        raise InvalidPackage()
    return pending


def recover(path, mark, store, hook=None, *, defer_verdict=False, shared=False):
    """TICKS-17 uses the deferred path, with a separate page set per transaction."""
    token = reuse_pages.set(shared)
    try:
        return _recover(path, mark, store, hook, defer_verdict or shared)
    finally:
        reuse_pages.reset(token)


def _recover(path, mark, store, hook, defer_verdict):
    """Read the base from the journal, validate against the separately committed target."""
    head, raw = _read(store)
    template, count, batch = unpack(raw)
    goal = head.pending or head.anchor
    if header(template) != goal.binding or count + len(batch) != goal.count:
        raise DifferentBranch()
    with closing(connect(path)) as db:
        row = db.execute("SELECT body,seal FROM arrivals WHERE n=?", (count,)).fetchone()
    if not row or type(row[0]) is not str or type(row[1]) is not bytes or len(row[1]) != 32:
        raise DifferentBranch()
    base = snapshot(template, row[0])
    initial = Anchor(header(base), count, row[1])
    if _plan(base, initial, batch)[-1] != goal:
        raise DifferentBranch()

    if head.pending is None:
        # Lost reply: the target must still match the whole checked journal.
        read_anchored((path, mark, batch[-1]), goal)
        if load(store) != head:
            raise StaleHead()
        return "already_confirmed"
    if initial != head.anchor:
        raise DifferentBranch()
    resume(store, (path, mark, base), head, batch, hook, defer_verdict=defer_verdict)
    return "recovered"


if __name__ == "__main__":
    try:
        args = sys.argv[1:]
        deferred = args[:1] == ["--defer-verdict"]
        shared = args[:1] == ["--shared-pages"]
        print(recover(*map(Path, args[1:] if deferred or shared else args),
                      defer_verdict=deferred, shared=shared))
    except (ValueError, sqlite3.Error, OSError, DecimalException) as error:
        print(type(error).__name__)
        sys.exit(2)
