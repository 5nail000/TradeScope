"""TICKS-23. Replace a failed test dispatcher with one interrupted handoff."""
from contextlib import closing, contextmanager
from dataclasses import replace

from fence_restart import Coordinator, Quarantined, acquire, locked, submit
from stage_report import check
from tick_anchor_store import load
from tick_handoff import _apply, _attach
from tick_package import recover
from tick_quarantine import isolate
from tick_recovery import connect, header
from tick_versions import ChangedArrival


@contextmanager
def takeover(folder, failed, peer, proof, expected, *, hook=None):
    """External monitor has joined the dead writer and retained both original grants."""
    scope = failed.scope
    epoch = failed.generation
    check(epoch == peer.generation and scope == peer.scope and {failed.slot, peer.slot} == {0, 1}
          and failed.symbol != peer.symbol and expected.pending is not None, "Invalid grants")
    with locked(folder, "leader", scope) as leader:
        check(leader is not None, "Dispatcher still alive")
        with locked(folder, f"slot{failed.slot}", scope) as vacant:
            check(vacant is not None, "Failed writer still busy")
            with locked(folder, f"slot{peer.slot}", scope) as occupied:
                check(occupied is None, "Peer no longer blocked")
            with closing(connect(folder/"state.sqlite")) as db, db:
                _attach(db, proof)
                db.execute("BEGIN IMMEDIATE")
                outcome = _apply(db, failed, expected, None)
                check(db.execute("SELECT g,slot,symbol,done FROM work WHERE g>=?", (epoch,)).fetchall()
                      == [(epoch, peer.slot, peer.symbol, 0)], "Unverified peer assignment")
                check(not db.execute("SELECT 1 FROM ready WHERE g>=?", (epoch,)).fetchone(),
                      "Unexpected readiness")
                db.execute("INSERT INTO epoch VALUES(?,1)", (epoch+1,))
                if hook:
                    hook("before_rotation_commit")
        yield Coordinator(folder, scope, epoch+1, leader), outcome


def recheck(leader, files, src, target, *, completed=False, quarantine=True, hook=None):
    """Require a fresh grant and full anchored replay even for an old writer's durable result."""
    check(leader.leader.in_transaction and target.pending is not None, "Missing authority")
    check(target.pending.binding == target.anchor.binding == header(src), "Wrong instrument")
    label = f"{src.symbol}@{target.generation}"
    final = replace(target, anchor=target.pending, pending=None)
    with acquire(leader.folder, leader.scope, leader.epoch, label) as grant:
        check(grant is not None, "No free slot")
        check(load(files[2]) == (final if completed else target), "Wrong record")
        damaged = None
        try:
            status = recover(*files, defer_verdict=True)
        except ChangedArrival as error:
            if not completed or not quarantine:
                raise
            damaged = error.number
        else:
            check(status == ("already_confirmed" if completed else "recovered")
                  and load(files[2]) == final, "Unverified history")
            check(submit(leader.folder, grant), "New grant rejected")
    if damaged is not None:
        isolate(leader, grant, files, src, target, damaged, hook=hook)
        raise Quarantined(label)
    check(leader.accept(grant.slot, label), "Fresh candidate rejected")
    check(not leader.accept(grant.slot, label), "Duplicate readiness")
    return grant
