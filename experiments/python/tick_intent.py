"""TICKS-13. Record the expected continuation before changing a disposable journal."""
from contextlib import closing
from dataclasses import replace

from tick_anchor_store import PendingUpdate, StaleHead, _configure, _load, _publish, confirm
from tick_anchors import Anchor, DifferentBranch, InvalidAnchor, advance_anchor, read_anchored
from tick_recovery import connect, encode, header
from tick_versions import collect, observe, seal, snapshot


def _plan(base, initial, continuation):
    if header(base) != initial.binding or not continuation:
        raise InvalidAnchor()
    result = [initial]
    previous = base
    for src in continuation:
        body = encode(src.rows)
        if src.rows == previous.rows or snapshot(base, body) != src:
            raise DifferentBranch()
        n = result[-1].count + 1
        result.append(Anchor(initial.binding, n, seal(result[-1].seal, n, body)))
        previous = src
    return result


def reserve(store, journal, expected, continuation, *, stage=None):
    """Use only the last confirmed snapshot as a base. No implicit cancellation."""
    if expected.pending is not None:
        raise PendingUpdate()
    read_anchored(journal, expected.anchor)
    target = _plan(journal[2], expected.anchor, tuple(continuation))[-1]
    return _publish(store, expected, replace(expected, pending=target), retry=True, stage=stage)


def resume(store, journal, expected, continuation, hook=None, *, defer_verdict=False):
    """Recover from zero, some or all planned writes. Caller supplies the original batch."""
    if expected.pending is None:
        raise PendingUpdate("No reserved continuation")
    path, mark, base = journal
    sources = (base, *continuation)
    plan = _plan(base, expected.anchor, sources[1:])
    if plan[-1] != expected.pending:
        raise DifferentBranch()

    # Cooperating writers must own this generation through each journal commit.
    # No lock is needed across a crash: the committed reservation survives it.
    with closing(connect(store)) as guard, guard:
        _configure(guard)
        guard.execute("BEGIN IMMEDIATE")
        if _load(guard) != expected:
            raise StaleHead()
        with closing(connect(path)) as db:
            n = db.execute("SELECT COUNT(*) FROM arrivals").fetchone()[0]
        offset = n - expected.anchor.count
        if not 0 <= offset < len(plan):
            raise DifferentBranch()
        # The count is only a hint. Verify all recorded rows before any append.
        current = advance_anchor((path, mark, sources[offset]), expected.anchor)
        if current != plan[offset]:
            raise DifferentBranch()
        if hook:
            hook("before_ticks")
        for index in range(offset+1, len(plan)):
            if defer_verdict:
                # TICKS-16: check both ends of this single commit. No verdict is
                # published until confirm() reopens and validates the whole chain.
                collect(path, mark, sources[index], append=True, boundary=(plan[index-1], plan[index]))
            else:
                observe(path, mark, sources[index])
            if hook:
                hook(f"written_{index}")

    # Another writer can take over between these transactions. confirm checks
    # the complete chain and generation again before clearing the reservation.
    if hook:
        hook("before_confirm")
    return confirm(store, (path, mark, sources[-1]), expected, hook)
