"""TICKS-22. Single-transaction retirement in a disposable two-database fixture."""
from contextlib import closing
from dataclasses import replace
from pathlib import Path

from fence_restart import generation, locked
from stage_report import check
from tick_anchor_store import _fields, _load
from tick_package import unpack
from tick_recovery import connect, encode, header
from tick_versions import seal


def _attach(db, proof):
    db.execute("ATTACH DATABASE ? AS proof", (Path(proof).resolve().as_uri()+"?mode=rw",))
    for schema in ("main", "proof"):
        check(db.execute(f"PRAGMA {schema}.journal_mode").fetchone() == ("delete",),
              "Unsupported journal mode")
        db.execute(f"PRAGMA {schema}.synchronous=FULL")
        check(db.execute(f"PRAGMA {schema}.synchronous").fetchone() == (2,),
              "Unexpected synchronization mode")


def _check_binding(db, grant, expected):
    rows = db.execute("SELECT id,body FROM proof.package").fetchall()
    check(len(rows) == 1 and rows[0][0] == 1, "Missing pending package")
    src, count, batch = unpack(rows[0][1])
    check(header(src) == expected.anchor.binding and expected.anchor.count == count
          and grant.symbol == f"{src.symbol}@{expected.generation}", "Wrong package binding")
    chain = expected.anchor.seal
    for item in batch:
        count += 1
        chain = seal(chain, count, encode(item.rows))
    check((count, chain) == (expected.pending.count, expected.pending.seal), "Wrong pending branch")


def _apply(db, grant, expected, hook):
    scope = grant.scope
    check(db.execute("SELECT * FROM main.witness").fetchall() ==
          [("state", scope.terminal, scope.account, scope.assignment)], "Wrong queue")
    check(generation(db) == grant.generation, "Stale dispatcher")
    successor = replace(expected, generation=expected.generation+1)
    current = _load(db, attached=True)
    identity = (grant.generation, grant.slot, grant.symbol)
    previous = _fields(expected)
    target = _fields(successor)
    receipt = (previous[-1], target[-1])
    exists = db.execute("SELECT 1 FROM main.sqlite_master WHERE type='table' AND name='handoffs'").fetchone()
    recorded = db.execute("SELECT prior,successor FROM main.handoffs WHERE g=? AND slot=? AND symbol=?",
                          identity).fetchall() if exists else []
    work = db.execute("SELECT slot,symbol,done FROM main.work WHERE g=? AND (slot=? OR symbol=?)",
                      identity).fetchall()
    check(not db.execute("SELECT 1 FROM main.ready WHERE g=? AND symbol=?",
                         (grant.generation, grant.symbol)).fetchall(), "Already accepted")
    if recorded:
        check(recorded == [receipt] and not work and current == successor, "Stale handoff receipt")
        _check_binding(db, grant, expected)
        return "replayed"
    check(work == [(grant.slot, grant.symbol, 0)], "Assignment no longer outstanding")
    check(current == expected and current.pending is not None, "Changed confirmation")
    _check_binding(db, grant, expected)
    if not exists:
        db.execute("CREATE TABLE main.handoffs(g INTEGER, slot INTEGER, symbol TEXT, "
                   "prior BLOB NOT NULL, successor BLOB NOT NULL, PRIMARY KEY(g,slot,symbol))")
    if hook:
        hook("before_change")
    changed = db.execute("UPDATE proof.confirmed SET generation=?,checksum=? WHERE id=1 AND checksum=?",
                         (successor.generation, target[-1], previous[-1]))
    check(changed.rowcount == 1 and _load(db, attached=True) == successor, "Lost confirmation")
    if hook:
        hook("after_generation")
    removed = db.execute("DELETE FROM main.work WHERE g=? AND slot=? AND symbol=? AND done=0", identity)
    check(removed.rowcount == 1, "Lost assignment")
    if hook:
        hook("after_release")
    db.execute("INSERT INTO main.handoffs VALUES(?,?,?,?,?)", identity + receipt)
    if hook:
        hook("before_commit")
    return "applied"


def commit_handoff(folder, grant, proof, expected, hook=None):
    """Controller has verified writer exit and assignment. Never publish readiness here."""
    check(grant.slot in (0, 1) and expected.pending is not None, "Invalid handoff")
    with locked(folder, f"slot{grant.slot}", grant.scope) as slot:
        check(slot is not None, "Writer slot still busy")
        with closing(connect(folder/"state.sqlite")) as db, db:
            _attach(db, proof)
            db.execute("BEGIN IMMEDIATE")
            result = _apply(db, grant, expected, hook)
        if hook:
            hook("after_commit")
        return result
