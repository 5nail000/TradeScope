"""TICKS-12/13. One disposable SQLite confirmation file per synthetic instrument."""
from contextlib import closing
from dataclasses import dataclass, replace
from hashlib import sha256

from tick_anchors import (Anchor, AnchorError, InvalidAnchor, MissingAnchor, advance_anchor,
                          initial_anchor, read_anchored)
from tick_recovery import connect
from tick_version_metrics import evaluate_versions


@dataclass(frozen=True)
class Head:
    generation: int
    anchor: Anchor
    pending: Anchor | None = None


class StaleHead(AnchorError):
    pass


class PendingUpdate(AnchorError):
    pass


def _fields(head):
    a = head.anchor
    if (type(head.generation) is not int or head.generation < 1
            or type(a.count) is not int or a.count < 1 or type(a.binding) is not str
            or not a.binding or type(a.seal) is not bytes or len(a.seal) != 32):
        raise InvalidAnchor()
    p = head.pending
    if p is not None and (p.binding != a.binding or type(p.count) is not int
                          or not a.count < p.count < 2**63
                          or type(p.seal) is not bytes or len(p.seal) != 32):
        raise InvalidAnchor()
    pending = b"" if p is None else p.count.to_bytes(8, "big") + p.seal
    digest = sha256(f"TICKS-13|{head.generation}|{a.count}|{a.binding}|".encode() + a.seal + pending)
    return head.generation, a.binding, a.count, a.seal, pending, digest.digest()


def _load(db, *, attached=False):
    table = "proof.confirmed" if attached else "main.confirmed"
    rows = db.execute("SELECT id,generation,binding,n,seal,pending,checksum FROM "+table).fetchall()
    if not rows:
        raise MissingAnchor()
    _, generation, binding, n, seal, raw, _ = rows[0]
    if type(raw) is not bytes or len(raw) not in (0, 40):
        raise InvalidAnchor()
    pending = Anchor(binding, int.from_bytes(raw[:8], "big"), raw[8:]) if raw else None
    head = Head(generation, Anchor(binding, n, seal), pending)
    if rows != [(1, *_fields(head))]:
        raise InvalidAnchor()
    return head


def _configure(db):
    if db.execute("PRAGMA journal_mode").fetchone() != ("delete",):
        raise InvalidAnchor("Unexpected journal mode")
    db.execute("PRAGMA synchronous=FULL")


def provision(path, journal):
    """Trusted start only, exclusively create a new test file."""
    head = Head(1, initial_anchor(journal))
    path.touch(exist_ok=False)
    with closing(connect(path)) as db, db:
        _configure(db)
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE confirmed(id INTEGER PRIMARY KEY CHECK(id=1), "
                   "generation INTEGER, binding TEXT, n INTEGER, seal BLOB, pending BLOB, checksum BLOB)")
        db.execute("INSERT INTO confirmed VALUES(1,?,?,?,?,?,?)", _fields(head))
    return head


def load(path):
    # rw allows SQLite to recover a hot journal without creating an absent database.
    with closing(connect(path)) as db:
        return _load(db)


def _publish(path, expected, target, *, retry=False, hook=None, stage=None):
    if hook:
        hook("prepared")
    with closing(connect(path)) as db, db:
        _configure(db)
        db.execute("BEGIN IMMEDIATE")
        current = _load(db)
        if current == target and retry:
            return current
        if current != expected:
            raise StaleHead()
        if stage is not None:
            stage(db)
        if hook:
            hook("before_update")
        db.execute("UPDATE confirmed SET generation=?,binding=?,n=?,seal=?,pending=?,checksum=? WHERE id=1",
                   _fields(target))
        if hook:
            hook("updated")
    if hook:
        hook("committed")
    return target


def confirm(path, journal, expected, hook=None):
    """Verify the entire continuation before taking the confirmation write lock."""
    verified = advance_anchor(journal, expected.anchor)
    if expected.pending is not None and verified != expected.pending:
        raise PendingUpdate()
    target = replace(expected, anchor=verified, pending=None)
    return _publish(path, expected, target, retry=True, hook=hook)


def transfer(path, expected):
    """Simulated handoff by the controller, including with unchanged tick count."""
    return _publish(path, expected, replace(expected, generation=expected.generation + 1))


def evaluate_stored(positions, advisers, journals, stores):
    def read(path, mark, src):
        store = stores.get(src.symbol)
        if store is None:
            raise MissingAnchor()
        before = load(store)
        if before.pending is not None:
            raise PendingUpdate()
        result = read_anchored((path, mark, src), before.anchor)
        if load(store) != before:
            raise StaleHead()
        return result

    return evaluate_versions(positions, advisers, journals, reader=read)
