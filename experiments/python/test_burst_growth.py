"""BURST-09. Small synthetic profiles. No absolute host timing expectations."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from burst_growth import Trial, journal_bytes, ready, run, timings
from burst_index_report import source
from burst_store import database
from protocol_lab import Reject


class GrowthTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.trial = Trial(Path(folder.name)/"sender", source(1), True)

    def test_refusals_and_unique_losses_are_different(self):
        rows = run((0, 1, 4), repeats=2)
        self.assertEqual(len(rows), 10)
        self.assertEqual([(r["missing"], r["recovered"]) for r in rows],
                         [(0, 0), (0, 0), (64, 0), (64, 0), (256, 0), (64, 0),
                          (128, 128), (32, 32), (0, 256), (0, 64)])
        self.assertEqual([r["retained"] for r in rows[:6]], [0, 0, 1, 1, 1, 1])
        self.assertTrue(all(r["open_ms"]["n"] == 2 for r in rows))
        for index in (4, 5):
            self.assertEqual(rows[index]["journal"], rows[index+4]["journal"])

    def test_page_accounting_preserves_original(self):
        t = self.trial
        before = t.inspect()["journal"]
        t.grow(8)
        original = t.queue.read_bytes()
        with database(t.queue) as db:
            size = journal_bytes(db)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM refused_events").fetchone(), (512,))
        self.assertEqual(original, t.queue.read_bytes())
        self.assertGreater(size, before)
        self.assertLess(size, len(original))

    def test_missing_early_evidence_prevents_timed_restart(self):
        t = self.trial
        t.grow(5)
        with database(t.queue) as db, db:
            db.execute("DELETE FROM refused_events WHERE n=1 AND ordinal=0")
        with self.assertRaises(Reject):
            ready(t.queue, t.scope, t.issued)

    def test_open_transaction_prevents_sampling(self):
        with database(self.trial.queue) as db:
            db.execute("BEGIN IMMEDIATE")
            with self.assertRaisesRegex(ValueError, "Finish the writer"):
                journal_bytes(db)
            self.assertTrue(db.in_transaction)
            db.rollback()

    def test_retired_gaps_remain_auditable_after_recovery(self):
        t = self.trial
        t.grow(12)
        t.recover(64)
        self.assertEqual(t.inspect()["missing"], 0)
        with database(t.receiver) as inbox, inbox:
            inbox.execute("UPDATE observations SET body=X'00' WHERE seq='1'")
        with self.assertRaises(ValueError):
            t.inspect()

    def test_percentiles_use_all_recorded_samples(self):
        self.assertEqual(timings(range(21)), {"n": 21, "p50": 10, "p95": 19, "p100": 20})

    def test_invalid_profiles_are_rejected(self):
        for levels in ((), (0,), (-1, 1), (2, 1), (1, 1), (True,), (513,)):
            with self.assertRaises(ValueError):
                run(levels, repeats=1)
        with self.assertRaises(ValueError):
            run((1,), repeats=0)
