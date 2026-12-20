"""TICKS-23. Preserve the pre-crash evidence until takeover is fully verified."""
from contextlib import closing, ExitStack
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from fence_restart import acquire, generation, initialize, locked
from tick_anchor_store import load, transfer
from tick_deferred_profile import hashes
from tick_dual_stall import SCOPE, prepare
from tick_handoff import commit_handoff
from tick_package import recover
from tick_package_profile import clone
from tick_recovery import connect
from tick_takeover import recheck, takeover
from tick_takeover_report import scenario


class TakeoverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)
        cls.templates = prepare(cls.root, 3)

    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.folder = self.root/self._testMethodName
        self.folder.mkdir()
        self.queue = self.folder/"queue"
        self.queue.mkdir()
        initialize(self.queue, SCOPE)
        self.files = clone(self.templates[0][0], self.folder/"first")
        self.proof = self.files[2]
        self.head = load(self.proof)
        with acquire(self.queue, SCOPE, 1, "S00@1") as grant:
            self.dead = grant
        self.peer_lock = stack.enter_context(ExitStack())
        self.other = self.peer_lock.enter_context(acquire(self.queue, SCOPE, 1, "S01@1"))
        self.args = (self.queue, self.dead, self.other, self.proof, self.head)

    def state(self):
        with locked(self.queue, "state", SCOPE) as db:
            return (generation(db), db.execute("SELECT * FROM work ORDER BY g,slot").fetchall(),
                    db.execute("SELECT * FROM ready").fetchall(), load(self.proof))

    def test_primary_and_old_writer_cannot_be_preempted(self):
        initial = self.state()
        for resource in ("leader", "slot0"):
            with locked(self.queue, resource, SCOPE), self.assertRaises(ValueError), takeover(*self.args):
                self.fail()
        self.assertEqual(self.state(), initial)

    def test_peer_mismatch_rolls_back_both_files(self):
        initial = self.state()
        fake = replace(self.other, symbol="S02@1")
        with self.assertRaisesRegex(ValueError, "peer assignment"), takeover(
                self.queue, self.dead, fake, self.proof, self.head):
            self.fail()
        self.assertEqual(initial, self.state())

    def test_old_split_without_receipt_rejected(self):
        transfer(self.proof, self.head)
        initial = self.state()
        with self.assertRaisesRegex(ValueError, "Changed confirmation"), takeover(*self.args):
            self.fail()
        self.assertEqual(initial, self.state())

    def test_bad_receipt_cannot_rotate(self):
        commit_handoff(self.queue, self.dead, self.proof, self.head)
        with locked(self.queue, "state", SCOPE) as db:
            db.execute("UPDATE handoffs SET successor=prior")
        initial = self.state()
        with self.assertRaisesRegex(ValueError, "Stale handoff receipt"), takeover(*self.args):
            self.fail()
        self.assertEqual(self.state(), initial)

    def test_rotation_exception_and_retry(self):
        def interrupt(stage):
            self.assertEqual(stage, "before_rotation_commit")
            raise RuntimeError("interrupted")

        initial = self.state()
        with self.assertRaisesRegex(RuntimeError, "interrupted"), takeover(*self.args, hook=interrupt):
            self.fail()
        self.assertEqual(self.state(), initial)
        with takeover(*self.args) as (leader, action):
            self.assertEqual((leader.epoch, action), (2, "applied"))
        saved = hashes((self.proof, self.queue/"state.sqlite"))
        with self.assertRaisesRegex(ValueError, "Stale dispatcher"), takeover(*self.args):
            self.fail()
        self.assertEqual(hashes((self.proof, self.queue/"state.sqlite")), saved)

    def test_unexpected_readiness_blocks_rotation(self):
        with locked(self.queue, "state", SCOPE) as db:
            db.execute("INSERT INTO ready VALUES(2, 'S00@2')")
        initial = self.state()
        with self.assertRaisesRegex(ValueError, "Unexpected readiness"), takeover(*self.args):
            self.fail()
        self.assertEqual(self.state(), initial)

    def test_mismatched_label_never_submitted(self):
        with takeover(*self.args) as (leader, _):
            initial = self.state()
            with self.assertRaisesRegex(ValueError, "Wrong instrument"):
                recheck(leader, self.files, self.templates[1][2][0], load(self.proof))
            self.assertEqual(self.state(), initial)

    def test_corrupt_middle_of_completed_journal_not_accepted(self):
        with takeover(*self.args) as (leader, _):
            target = load(self.proof)
            recover(*self.files, defer_verdict=True)
            with closing(connect(self.files[0])) as db, db:
                db.execute("UPDATE arrivals SET body=(SELECT body FROM arrivals WHERE n=1) WHERE n=2")
            with self.assertRaisesRegex(ValueError, "Changed arrival"):
                recheck(leader, self.files, self.templates[0][2][0], target,
                        completed=True, quarantine=False)
            epoch, work, ready, _ = self.state()
            self.assertEqual((epoch, ready), (2, []))
            self.assertIn((2, 0, "S00@2", 0), work)
            # Negative control: the faulty journal retains the only logical vacancy.
            with locked(self.queue, "slot0", SCOPE) as guard:
                self.assertIsNotNone(guard)
            with acquire(self.queue, SCOPE, 2, "S02@1") as waiting:
                self.assertIsNone(waiting)

    def test_idle_peer_needs_a_different_recovery_path(self):
        initial = self.state()
        self.peer_lock.close()
        with self.assertRaisesRegex(ValueError, "Peer no longer blocked"), takeover(*self.args):
            self.fail()
        self.assertEqual(self.state(), initial)

    def test_real_dispatcher_exits_either_side_of_commit(self):
        for slot, point, result in ((0, "before_commit", "applied"), (1, "after_commit", "replayed")):
            with self.subTest(point=point):
                row = scenario(self.folder/point, self.templates, slot, point)
                self.assertEqual((row["outcome"], row["ready"], row["late"]), (result, 3, "rejected"))
