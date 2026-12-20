"""TICKS-24. Faults, stale decisions and loss of the rejection response."""
from contextlib import ExitStack
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from fence_restart import Coordinator, Grant, Quarantined, acquire, initialize, locked, recover, submit
from tick_anchor_store import load
from tick_deferred_profile import hashes
from tick_dual_stall import SCOPE, prepare
from tick_package import recover as replay
from tick_package_profile import clone
from tick_quarantine import isolate
from tick_quarantine_report import LostReply, corrupt, drop_reply, scenario
from tick_takeover import recheck


class QuarantineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)
        cls.inputs = prepare(cls.root, 3)
        cls.finished = clone(cls.inputs[0][0], cls.root/"finished")
        cls.target = load(cls.finished[2])
        cls.src = cls.inputs[0][2][0]
        replay(*cls.finished, defer_verdict=True)

    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.folder = self.root/self._testMethodName
        self.folder.mkdir()
        self.queue = self.folder/"queue"
        self.queue.mkdir()
        initialize(self.queue, SCOPE)
        self.files = clone(self.finished, self.folder/"damaged")
        corrupt(self.files)
        self.primary = stack.enter_context(ExitStack())
        lock = self.primary.enter_context(locked(self.queue, "leader", SCOPE))
        self.leader = Coordinator(self.queue, SCOPE, 1, lock)
        self.grant = Grant(SCOPE, 1, 0, "S00@1")
        self.args = (self.leader, self.grant, self.files, self.src, self.target, 2)

    def state(self):
        with locked(self.queue, "state", SCOPE) as db:
            return tuple(db.execute("SELECT * FROM "+table).fetchall()
                         for table in ("work", "ready", "quarantine"))

    def reject(self, hook=None):
        recheck(self.leader, self.files, self.src, self.target, completed=True, hook=hook)

    def assign(self):
        with acquire(self.queue, SCOPE, 1, self.grant.symbol) as grant:
            self.assertEqual(grant, self.grant)

    def test_isolation_requires_reproducible_damage_and_exact_arrival(self):
        self.assign()
        before = self.state()
        with self.assertRaisesRegex(ValueError, "Damage not reproduced"):
            isolate(self.leader, self.grant, self.finished, *self.args[3:])
        with self.assertRaisesRegex(ValueError, "Different damaged"):
            isolate(*self.args[:-1], 3)
        self.assertEqual(self.state(), before)

    def test_wrong_grant_stream_or_confirmation_cannot_release(self):
        self.assign()
        before = self.state()
        for bad in (replace(self.grant, slot=1), replace(self.grant, generation=2),
                    replace(self.grant, symbol="S01@1")):
            with self.assertRaises(ValueError):
                isolate(self.leader, bad, *self.args[2:])
        with self.assertRaisesRegex(ValueError, "Wrong stream"):
            isolate(*self.args[:3], self.inputs[1][2][0], self.target, 2)
        with self.assertRaisesRegex(ValueError, "Changed confirmation"):
            isolate(self.leader, self.grant, self.inputs[0][0], *self.args[3:])
        self.assertEqual(self.state(), before)

    def test_live_and_completed_owners_are_protected(self):
        with acquire(self.queue, SCOPE, 1, self.grant.symbol):
            with self.assertRaisesRegex(ValueError, "still active"):
                isolate(*self.args)
            self.assertTrue(submit(self.queue, self.grant))
        with self.assertRaisesRegex(ValueError, "Unverified assignment"):
            isolate(*self.args)
        self.assertTrue(self.leader.accept(0, self.grant.symbol))
        with self.assertRaisesRegex(ValueError, "Already accepted"):
            isolate(*self.args)

    def test_both_precommit_exceptions_keep_assignment(self):
        def stop(point):
            if point == cut:
                raise RuntimeError("interrupted")

        saved = hashes(self.files)
        for cut in ("recorded", "before_commit"):
            with self.assertRaisesRegex(RuntimeError, "interrupted"):
                if cut == "recorded":
                    self.reject(stop)
                else:
                    isolate(*self.args, hook=stop)
            self.assertEqual(self.state(), ([(1, 0, self.grant.symbol, 0)], [], []))
        self.assertEqual(isolate(*self.args), "isolated")
        self.assertEqual(hashes(self.files), saved)
        self.assertEqual(self.state()[:2], ([], []))

    def test_lost_reply_and_reassigned_slot(self):
        with self.assertRaises(LostReply):
            self.reject(drop_reply)
        with acquire(self.queue, SCOPE, 1, "S02@1") as grant:
            self.assertEqual(grant.slot, 0)
            paths = (*self.files, self.queue/"state.sqlite")
            saved = hashes(paths)
            self.assertEqual(isolate(*self.args), "replayed")
            self.assertEqual(hashes(paths), saved)
            self.assertFalse(submit(self.queue, self.grant))
            self.assertTrue(submit(self.queue, grant))
        self.assertTrue(self.leader.accept(0, grant.symbol))
        self.assertFalse(self.leader.accept(0, self.grant.symbol))

    def test_bad_receipt_never_replayed(self):
        with self.assertRaises(Quarantined):
            self.reject()
        with locked(self.queue, "state", SCOPE) as db:
            db.execute("UPDATE quarantine SET reason='different'")
        before = self.state()
        with self.assertRaisesRegex(ValueError, "Conflicting quarantine"):
            isolate(*self.args)
        self.assertEqual(self.state(), before)

    def test_same_version_stays_blocked_after_epoch_change(self):
        with self.assertRaises(Quarantined):
            self.reject()
        self.primary.close()
        with recover(self.queue, SCOPE, 1) as new:
            with self.assertRaises(Quarantined), acquire(self.queue, SCOPE, new.epoch, self.grant.symbol):
                self.fail()
            with acquire(self.queue, SCOPE, new.epoch, "S01@1") as fresh:
                self.assertEqual(fresh.slot, 0)
            self.assertEqual(len(self.state()[2]), 1)

    def test_missing_package_is_not_a_changed_arrival(self):
        from contextlib import closing
        from tick_package import MissingPackage
        from tick_recovery import connect
        with closing(connect(self.files[2])) as db, db:
            db.execute("DROP TABLE package")
        with self.assertRaises(MissingPackage):
            self.reject()
        self.assertEqual(self.state(), ([(1, 0, self.grant.symbol, 0)], [], []))

    def test_both_slots_with_a_live_peer(self):
        for slot in (0, 1):
            row = scenario(self.folder/str(slot), self.inputs, slot)
            self.assertEqual((row["ready"], row["arrival"], row["retry"]), (2, 2, "replayed"))
