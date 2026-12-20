"""TICKS-24. Exclude one damaged journal version in a temporary queue."""
from dataclasses import replace

from fence_restart import generation, locked
from stage_report import check
from tick_anchor_store import load
from tick_anchors import read_anchored
from tick_recovery import header
from tick_versions import ChangedArrival


def _seen(db, grant, receipt):
    check(generation(db) == grant.generation, "Stale dispatcher")
    rows = db.execute("SELECT symbol,g,slot,binding,seal,reason,arrival FROM quarantine "
                      "WHERE symbol=?", (grant.symbol,)).fetchall()
    check(not db.execute("SELECT 1 FROM ready WHERE g>=? AND symbol=?",
                         (grant.generation, grant.symbol)).fetchone(), "Already accepted")
    work = db.execute("SELECT g,slot,done FROM work WHERE g>=? AND symbol=?",
                      (grant.generation, grant.symbol)).fetchall()
    if rows:
        check(rows == [receipt] and not work, "Conflicting quarantine")
        return True
    check(work == [(grant.generation, grant.slot, 0)], "Unverified assignment")
    return False


def isolate(leader, grant, files, src, target, arrival, *, hook=None):
    """Retry a lost response by exact receipt. A new rejection requires a fresh checked read."""
    check(leader.leader.in_transaction and leader.scope == grant.scope
          and leader.epoch == grant.generation and grant.slot in (0, 1), "Wrong authority")
    goal = target.pending
    check(goal is not None and goal.binding == target.anchor.binding == header(src)
          and grant.symbol == f"{src.symbol}@{target.generation}"
          and type(arrival) is int and 1 <= arrival <= goal.count, "Wrong stream")
    receipt = (grant.symbol, grant.generation, grant.slot, goal.binding, goal.seal,
               "changed_arrival", arrival)
    with locked(leader.folder, "state", leader.scope) as db:
        if _seen(db, grant, receipt):
            return "replayed"
    with locked(leader.folder, f"slot{grant.slot}", leader.scope) as slot:
        check(slot is not None, "Writer still active")
        # Never hold the shared queue transaction during history reads.
        final = replace(target, anchor=goal, pending=None)
        check(load(files[2]) == final, "Changed confirmation")
        try:
            read_anchored((*files[:2], src), goal)
        except ChangedArrival as error:
            check(error.number == arrival, "Different damaged arrival")
        else:
            raise ValueError("Damage not reproduced")
        check(load(files[2]) == final, "Changed confirmation")
        with locked(leader.folder, "state", leader.scope) as db:
            if _seen(db, grant, receipt):
                return "replayed"
            db.execute("INSERT INTO quarantine VALUES(?,?,?,?,?,?,?)", receipt)
            if hook:
                hook("recorded")
            deleted = db.execute("DELETE FROM work WHERE g=? AND slot=? AND symbol=? AND done=0",
                                 (grant.generation, grant.slot, grant.symbol))
            check(deleted.rowcount == 1, "Lost assignment")
            if hook:
                hook("before_commit")
        if hook:
            hook("after_commit")
    return "isolated"
