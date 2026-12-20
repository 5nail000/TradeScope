"""TICKS-13. Verify a pending chain before allowing MAE/MFE publication."""
from contextlib import closing
from dataclasses import replace
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from tick_anchor_store import PendingUpdate, StaleHead, confirm, load, provision, transfer
from tick_anchors import DifferentBranch, InvalidAnchor
from tick_anchors_report import save, source, start
from tick_intent import reserve, resume
from tick_intent_report import BATCH, report
from tick_recovery import connect
from tick_versions import observe, sealed_view


class IntentTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name)
        self.journal = start(folder, "local", source())
        self.store = folder/"proof.sqlite"
        self.old = provision(self.store, self.journal)
        self.pending = reserve(self.store, self.journal, self.old, BATCH)

    def test_interruption_points(self):
        result = report()
        self.assertEqual(len(result), 5)
        self.assertEqual(sum(r["pending"] for r in result.values()), 4)
        self.assertEqual(result["updated"]["after_rollback"], ["peer"])
        self.assertTrue(all(r["final"] == ["before", "peer"] for r in result.values()))

    def test_cannot_supersede_or_clear_pending(self):
        args = (self.store, self.journal)
        self.assertEqual(reserve(*args, self.old, BATCH), self.pending)
        with self.assertRaises(PendingUpdate):
            reserve(*args, self.pending, BATCH)
        with self.assertRaises(PendingUpdate):
            confirm(*args, self.pending)
        with self.assertRaises(StaleHead):
            confirm(*args, self.old)
        with self.assertRaises(StaleHead):
            reserve(*args, self.old, (source("2"), source()))
        self.assertEqual(load(self.store), self.pending)

    def test_invalid_replay_preserves_both_files(self):
        saved = save(self.journal)
        batches = [(source(),), (source("4"),), (source("2"), source()),
                   (*BATCH, source("4")), (replace(BATCH[0], role=1), source())]
        for batch in batches:
            with self.assertRaises(DifferentBranch):
                resume(self.store, self.journal, self.pending, batch)
        with self.assertRaises(InvalidAnchor):
            resume(self.store, self.journal, self.pending, ())
        self.assertEqual(saved, save(self.journal))
        self.assertEqual(load(self.store), self.pending)

    def test_wrong_local_branch_and_same_final_quote(self):
        observe(*self.journal[:2], source("2"))
        observe(*self.journal)
        saved = save(self.journal)
        with self.assertRaises(PendingUpdate):
            confirm(self.store, self.journal, self.pending)
        with self.assertRaises(DifferentBranch):
            resume(self.store, self.journal, self.pending, BATCH)
        self.assertEqual(saved, save(self.journal))
        self.assertEqual(load(self.store), self.pending)

    def test_repeated_failure_and_handoff_before_confirmation(self):
        def stop(phase):
            if phase == "written_1":
                raise InterruptedError()

        def handoff(phase):
            if phase == "before_confirm":
                transfer(self.store, self.pending)

        with self.assertRaises(InterruptedError):
            resume(self.store, self.journal, self.pending, BATCH, stop)
        with self.assertRaises(StaleHead):
            resume(self.store, self.journal, self.pending, BATCH, handoff)
        new = load(self.store)
        self.assertEqual(new.generation, 2)
        self.assertEqual(new.pending, self.pending.pending)
        saved = save(self.journal)
        finished = confirm(self.store, self.journal, new)
        self.assertEqual(finished.anchor, new.pending)
        self.assertEqual(save(self.journal), saved)
        self.assertEqual(sealed_view(*self.journal)[1]["arrivals"], 3)

    def test_missing_file_does_not_clear_reservation(self):
        path, mark, src = self.journal
        for missing in (path.with_name("absent.sqlite"), mark.with_name("missing.sqlite")):
            journal = (missing, mark, src) if missing.name == "absent.sqlite" else (path, missing, src)
            with self.assertRaises(sqlite3.OperationalError):
                resume(self.store, journal, self.pending, BATCH)
            self.assertFalse(missing.exists())
            self.assertEqual(load(self.store), self.pending)

    def test_corrupt_pending_marker(self):
        with closing(connect(self.store)) as db, db:
            db.execute("UPDATE confirmed SET pending=X''")
        with self.assertRaises(InvalidAnchor):
            load(self.store)
        with self.assertRaises(InvalidAnchor):
            resume(self.store, self.journal, self.pending, BATCH)

    def test_same_batch_after_another_cycle(self):
        done = resume(self.store, self.journal, self.pending, BATCH)
        again = reserve(self.store, self.journal, done, BATCH)
        self.assertEqual(again.pending.count, 5)
        self.assertNotEqual(again.pending.seal, self.pending.pending.seal)
        saved = save(self.journal)
        with self.assertRaises(StaleHead):
            resume(self.store, self.journal, self.pending, BATCH)
        self.assertEqual(save(self.journal), saved)
        self.assertEqual(resume(self.store, self.journal, again, BATCH).anchor, again.pending)
