"""WARM-21. Reissue hints only, using the WARM-17 disposable SQLite model.

The dispatcher object models an independently verified, live authority. A hint
is an untrusted wake-up, never a ticket. All file I/O here is on test fixtures.
"""
from contextlib import contextmanager
from dataclasses import dataclass

from fence_restart import locked
from grant_journal import append, replay
from stage_report import check


@dataclass(frozen=True)
class Notice:
    context: str
    epoch: int
    slot: int
    role: int

    @classmethod
    def for_owner(cls, ticket):
        return cls(ticket.scope.account, ticket.epoch, ticket.slot, ticket.role)


def pending(leader, state, queue, slot):
    """Called under the state lock with the separately published queue."""
    check(leader.leader.in_transaction and leader.epoch == state.epoch
          and state.scope == leader.catalog.scope, "Invalid dispatcher")
    check(type(queue) is tuple and len(queue) == 3 and all(type(x) is int for x in queue)
          and queue[0] == state.epoch, "Wrong queue generation")
    for s in (0, 1):
        owner = state.owners.get(s)
        check(owner is None or owner.epoch == state.epoch, "Rotation incomplete")
        check(queue[s+1] == (owner.role if owner else -1), "Queue and journal diverge")
    ticket = state.owners.get(slot)
    return ticket if ticket and ticket not in state.entered else None


def repair(leader, queue, slot, mailbox):
    """One nonblocking check for a missing notice. Never grant, retire or release.

    The mailbox is a set of visible tags. A busy slot or lock defers the attempt
    to a later dispatcher turn. Inconsistent persistent evidence raises instead.
    """
    check(type(slot) is int and slot in (0, 1), "Invalid slot")
    scope = leader.catalog.scope
    with locked(leader.folder, f"slot{slot}", scope) as owner:
        if owner is None:
            return False
        with locked(leader.folder, "state", scope) as db:
            if db is None:
                return False
            ticket = pending(leader, replay(db, scope), queue, slot)
            if ticket is None:
                return False
            notice = Notice.for_owner(ticket)
            if notice in mailbox:
                return False
            mailbox.add(notice)
            return True


@contextmanager
def receive(leader, queue, role, notice):
    """Only a committed entrance can start work. Hold the physical lock through it."""
    check(type(role) is int and role in range(10), "Invalid reader")
    scope = leader.catalog.scope
    if (type(notice) is not Notice or notice.context != leader.catalog.context
            or any(type(x) is not int for x in (notice.role, notice.epoch, notice.slot))
            or notice.epoch != leader.epoch or notice.role != role or notice.slot not in (0, 1)):
        yield None
        return
    with locked(leader.folder, f"slot{notice.slot}", scope) as owner:
        ticket = None
        if owner is not None:
            with locked(leader.folder, "state", scope) as db:
                if db is not None:
                    state = replay(db, scope)
                    candidate = pending(leader, state, queue, notice.slot)
                    if candidate and Notice.for_owner(candidate) == notice:
                        append(db, state, ["enter", notice.slot, candidate.ordinal])
                        ticket = candidate
        yield ticket
