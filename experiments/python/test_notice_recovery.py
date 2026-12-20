"""WARM-21. Synthetic assignments and isolated SQLite locks only."""
from contextlib import ExitStack
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from fence_restart import locked
from grant_journal import create, dispatch, read_state
from notice_recovery import Notice, receive, repair
from notice_report import compare
from recover_report import seal
from test_grant_journal import CAT, evidence
from test_journal_report import fixture
from verdict_recovery import digest


def archive():
    tip = CAT.context
    rows = []
    for seq, action in enumerate(fixture(), 1):
        if action[0] == "verdict":
            action[-1] = CAT.hashes[action[3]]
        body = seal(":".join(map(str, (CAT.context, seq, tip, *action))))
        rows.append((seq, body))
        tip = digest(body.encode("ascii"))
    return rows, [(1, len(rows), tip)]


class ReplayTests(unittest.TestCase):
    def test_delivery_never_changes_the_journal(self):
        results = compare(CAT, *archive(), evidence)
        self.assertTrue(results["same_model_head"])
        for mode, repaired, refused in (("control", 0, 0), ("lost", 12, 0),
                                         ("duplicate", 0, 12), ("delayed", 12, 12)):
            self.assertEqual(results["scenarios"][mode],
                             dict(entries=49, entrances=12, ready=10,
                                  repaired=repaired, refused=refused))

    def test_broken_source_stops_before_entering(self):
        rows, head = archive()
        with self.assertRaises(ValueError):
            compare(CAT, rows[:-1], head, lambda _: self.fail("Used unverified data"))


class NoticeTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        create(self.root, CAT)
        self.authority = ExitStack()
        self.addCleanup(self.authority.close)
        self.leader = self.authority.enter_context(dispatch(self.root, CAT, 0))
        self.ticket = self.leader.grant(0)
        self.queue = (1, 0, -1)
        self.notice = Notice.for_owner(self.ticket)
        self.visible = set()

    def state(self):
        return read_state(self.root, CAT)

    def test_second_drop_before_entrance_and_loss_after_entrance(self):
        before = self.state()
        for _ in range(2):
            self.assertTrue(repair(self.leader, self.queue, 0, self.visible))
            self.assertFalse(repair(self.leader, self.queue, 0, self.visible))
            self.assertEqual(self.visible.pop(), self.notice)
            self.assertEqual(self.state(), before)
        with receive(self.leader, self.queue, 0, self.notice) as ticket:
            self.assertEqual(ticket, self.ticket)
            self.assertIn(ticket, self.state().entered)
            self.assertFalse(repair(self.leader, self.queue, 0, self.visible))
        self.assertFalse(repair(self.leader, self.queue, 0, self.visible))
        self.assertEqual(self.state().seq, before.seq+1)
        self.assertFalse(self.visible)

    def test_foreign_malformed_and_wrong_slot_notifications(self):
        before = self.state()
        for fields in (dict(context="B"*64), dict(epoch=2), dict(slot=1), dict(slot=False),
                       dict(role=8), dict(role=False), dict(epoch=True)):
            with receive(self.leader, self.queue, 0, replace(self.notice, **fields)) as ticket:
                self.assertIsNone(ticket)
        with receive(self.leader, self.queue, 8, replace(self.notice, role=8)) as ticket:
            self.assertIsNone(ticket)
        self.assertEqual(self.state(), before)

    def test_busy_slot_or_busy_state_defers_without_reassignment(self):
        before = self.state()
        for name in ("slot0", "state"):
            with locked(self.root, name, CAT.scope):
                self.assertFalse(repair(self.leader, self.queue, 0, self.visible))
                with receive(self.leader, self.queue, 0, self.notice) as ticket:
                    self.assertIsNone(ticket)
            self.assertEqual(self.state(), before)
        self.assertTrue(repair(self.leader, self.queue, 0, self.visible))

    def test_inconsistent_queue_or_unconfirmed_leader_blocks(self):
        before = self.state()
        for queue in ((2, 0, -1), (1, -1, -1), (1, 0, 3), (1, False, -1), None):
            with self.assertRaises(ValueError):
                repair(self.leader, queue, 0, self.visible)
            with self.assertRaises(ValueError), receive(self.leader, queue, 0, self.notice):
                self.fail("Entry on inconsistent queue")
        with self.assertRaises(ValueError):
            repair(replace(self.leader, epoch=2), self.queue, 0, self.visible)
        self.assertEqual(self.state(), before)
        self.assertFalse(self.visible)

    def test_leader_lost_before_repair_cannot_wake_or_admit(self):
        before = self.state()
        self.leader.leader.rollback()
        with self.assertRaisesRegex(ValueError, "dispatcher"):
            repair(self.leader, self.queue, 0, self.visible)
        with self.assertRaisesRegex(ValueError, "dispatcher"), receive(
                self.leader, self.queue, 0, self.notice):
            self.fail("Entry without live dispatcher")
        self.assertEqual(self.state(), before)
        self.assertFalse(self.visible)

    def test_loss_after_release_does_not_resurrect_a_finished_role(self):
        with receive(self.leader, self.queue, 0, self.notice):
            pass
        self.leader.decide(self.ticket, evidence(self.ticket))
        self.leader.release(self.ticket)
        next_owner = self.leader.grant(0)
        queue = (1, next_owner.role, -1)
        self.assertTrue(repair(self.leader, queue, 0, self.visible))
        self.assertEqual(self.visible, {Notice.for_owner(next_owner)})
        with receive(self.leader, queue, 0, self.notice) as ticket:
            self.assertIsNone(ticket)
        self.assertEqual(self.state().ready, {0})
        self.assertEqual(self.state().owners, {0:next_owner})

    def test_corruption_stops_notice_and_entry(self):
        with locked(self.root, "state", CAT.scope) as db:
            db.execute("UPDATE head SET n=n-1")
        with self.assertRaisesRegex(ValueError, "head"):
            repair(self.leader, self.queue, 0, self.visible)
        with self.assertRaisesRegex(ValueError, "head"), receive(
                self.leader, self.queue, 0, self.notice):
            self.fail("Entry on corrupt journal")
        self.assertFalse(self.visible)

    def test_old_signal_after_rotation_and_same_role_reuse(self):
        self.authority.close()
        with dispatch(self.root, CAT, 1) as second:
            with self.assertRaisesRegex(ValueError, "Rotation"):
                repair(second, (2, 0, -1), 0, self.visible)
            second.release(self.ticket)
            fresh = second.grant(0)
            queue = (2, 0, -1)
            self.visible.add(self.notice)
            self.assertTrue(repair(second, queue, 0, self.visible))
            with receive(second, queue, 0, self.notice) as ticket:
                self.assertIsNone(ticket)
            with receive(second, queue, 0, Notice.for_owner(fresh)) as ticket:
                self.assertEqual(ticket, fresh)
            self.assertEqual(self.state().entered, {fresh})

    def test_two_busy_slots_survive_two_leader_failures(self):
        other = self.leader.grant(1)
        queue = (1, 0, 3)
        with ExitStack() as held:
            for t in (self.ticket, other):
                live = held.enter_context(receive(self.leader, queue, t.role, Notice.for_owner(t)))
                self.assertEqual(live, t)
            self.authority.close()
            for epoch in (2, 3):
                with dispatch(self.root, CAT, epoch-1) as current:
                    for s, t in enumerate((self.ticket, other)):
                        self.assertFalse(repair(current, (epoch, 0, 3), s, self.visible))
                        with self.assertRaises(RuntimeError):
                            current.release(t)
                        with receive(current, (epoch, 0, 3), t.role, Notice.for_owner(t)) as result:
                            self.assertIsNone(result)
                    self.assertEqual(self.state().owners, {0:self.ticket, 1:other})
        self.assertFalse(self.visible)
        self.assertFalse(self.state().ready)
