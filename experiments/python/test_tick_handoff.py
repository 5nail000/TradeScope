"""TICKS-22. Synthetic queue and proof databases, no terminal."""
from contextlib import closing
from dataclasses import replace
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from fence_restart import acquire, initialize, locked, submit
from tick_anchor_store import load, transfer
from tick_deferred_profile import hashes
from tick_dual_stall import SCOPE, label, prepare
from tick_handoff import commit_handoff
from tick_handoff_report import interrupt
from tick_package import pack
from tick_package_profile import clone
from tick_recovery import connect


class HandoffTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name)
        cls.inputs = prepare(cls.root, 2)

    def setUp(self):
        folder = self.root/self._testMethodName
        folder.mkdir()
        self.queue = folder/"queue"
        self.queue.mkdir()
        initialize(self.queue, SCOPE)
        self.files = clone(self.inputs[0][0], folder/"first")
        self.proof = self.files[2]
        self.head = load(self.proof)
        with acquire(self.queue, SCOPE, 1, label("S00", self.head)) as grant:
            self.grant = grant
        self.args = (self.queue, self.grant, self.proof, self.head)

    def state(self):
        with locked(self.queue, "state", SCOPE) as db:
            self.assertEqual(db.execute("SELECT * FROM ready").fetchall(), [])
            return db.execute("SELECT * FROM work ORDER BY slot").fetchall()

    def test_crash_and_retry_with_no_receipt_then_lost_reply(self):
        initial = self.state()
        for phase in ("before_change", "after_generation", "after_release", "before_commit"):
            interrupt(*self.args, phase)
            self.assertEqual(self.state(), initial)
            self.assertEqual(load(self.proof), self.head)
        interrupt(*self.args, "after_commit")
        self.assertEqual(self.state(), [])
        self.assertEqual(load(self.proof), replace(self.head, generation=2))
        files = (self.proof, self.queue/"state.sqlite")
        saved = hashes(files)
        self.assertEqual(commit_handoff(*self.args), "replayed")
        self.assertEqual(saved, hashes(files))

    def test_cannot_free_a_reassigned_slot(self):
        self.assertEqual(commit_handoff(*self.args), "applied")
        with acquire(self.queue, SCOPE, 1, "other@1") as other:
            self.assertEqual(other.slot, self.grant.slot)
            with self.assertRaisesRegex(ValueError, "still busy"):
                commit_handoff(*self.args)
        with self.assertRaisesRegex(ValueError, "Stale handoff receipt"):
            commit_handoff(*self.args)
        self.assertEqual(self.state(), [(1, 0, "other@1", 0)])
        self.assertEqual(load(self.proof).generation, 2)

    def test_changed_proof_without_receipt_is_not_success(self):
        transfer(self.proof, self.head)
        with self.assertRaisesRegex(ValueError, "Changed confirmation"):
            commit_handoff(*self.args)
        self.assertEqual(self.state(), [(1, 0, self.grant.symbol, 0)])
        self.assertEqual(load(self.proof).generation, 2)

    def test_unrelated_or_missing_proof_cannot_release(self):
        other = self.inputs[1][0][2]
        saved = hashes((other, self.proof))
        with self.assertRaisesRegex(ValueError, "Changed confirmation"):
            commit_handoff(self.queue, self.grant, other, self.head)
        missing = self.queue/"missing.sqlite"
        with self.assertRaises(sqlite3.OperationalError):
            commit_handoff(self.queue, self.grant, missing, self.head)
        self.assertFalse(missing.exists())
        self.assertEqual(hashes((other, self.proof)), saved)
        self.assertEqual(len(self.state()), 1)

    def test_completed_and_stale_assignments_rejected(self):
        self.assertTrue(submit(self.queue, self.grant))
        for grant in (self.grant, replace(self.grant, generation=2), replace(self.grant, slot=1)):
            with self.assertRaises(ValueError):
                commit_handoff(self.queue, grant, self.proof, self.head)
        self.assertEqual(self.state(), [(1, 0, self.grant.symbol, 1)])
        self.assertEqual(load(self.proof), self.head)

    def test_internally_valid_foreign_package_does_not_match_grant(self):
        other = self.inputs[1][0][2]
        before = hashes((other, self.proof))
        with self.assertRaisesRegex(ValueError, "Wrong package binding"):
            commit_handoff(self.queue, self.grant, other, load(other))
        self.assertEqual(hashes((other, self.proof)), before)
        self.assertEqual(len(self.state()), 1)

    def test_same_last_snapshot_different_chain_blocks_release(self):
        base, changed = self.inputs[0][2]
        rows = self.inputs[1][2][1].rows
        foreign = replace(changed, rows=rows, reference=rows)
        with closing(connect(self.proof)) as db, db:
            db.execute("UPDATE package SET body=?", (pack(base, 1, (foreign, base)),))
        with self.assertRaisesRegex(ValueError, "Wrong pending branch"):
            commit_handoff(*self.args)
        self.assertEqual(load(self.proof), self.head)
        self.assertEqual(len(self.state()), 1)

    def test_conflicting_receipt_blocks_retry(self):
        commit_handoff(*self.args)
        with locked(self.queue, "state", SCOPE) as db:
            db.execute("UPDATE handoffs SET successor=X'00'")
        with self.assertRaisesRegex(ValueError, "Stale handoff receipt"):
            commit_handoff(*self.args)
        self.assertEqual(load(self.proof).generation, 2)

    def test_unsupported_journal_mode_rejected(self):
        with closing(connect(self.proof)) as db:
            self.assertEqual(db.execute("PRAGMA journal_mode=WAL").fetchone(), ("wal",))
        with self.assertRaisesRegex(ValueError, "Unsupported journal mode"):
            commit_handoff(*self.args)
        self.assertEqual(len(self.state()), 1)
        self.assertEqual(load(self.proof), self.head)
