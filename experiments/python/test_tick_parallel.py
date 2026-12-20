"""TICKS-05. Synthetic independent tick journals, including duplicate timestamps."""
from contextlib import closing
from dataclasses import replace
from itertools import islice
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from test_tick_recovery import source
from tick_parallel import CRASHES, MID, STEP, recover, run_workers, trial
from tick_parallel_report import compare
from tick_recovery import COMPLETE_SIZE, CUT, connect, records, resume, seed, store, verify


class ParallelTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root/"0.sqlite"
        self.src = source()

    def test_isolation_on_both_sides_of_commits(self):
        inputs = (self.src, source(1))
        control, _ = trial(inputs)
        for stage, expected in CRASHES.items():
            with self.subTest(stage=stage):
                peers, (cursor, result) = trial(inputs, fault=stage, target=0)
                self.assertEqual(peers, {1: control[1]})
                self.assertEqual(cursor, expected)
                self.assertEqual(result, control[0])
                self.assertEqual(result["pages"], COMPLETE_SIZE)
                self.assertEqual([m["full_ticks"] for m in result["modes"]], [6, 6])

    def checkpoint(self, count=STEP, damage=False):
        seed(self.path, self.src)
        with closing(connect(self.path)) as db, db:
            seq, seal = db.execute("SELECT seq,hash FROM head").fetchone()
            rows = list(islice(records(self.src, 1, CUT), count))
            if damage:
                rows[0] = rows[0].rsplit("|", 1)[0]+"|-"
            store(db, seq, seal, rows)

    def test_intermediate_checkpoint_is_not_ready(self):
        self.checkpoint()
        with closing(connect(self.path, "ro")) as db:
            self.assertEqual(db.execute("SELECT seq FROM head").fetchone(), (MID,))
        with self.assertRaises(ValueError):
            verify(self.path, self.src)
        result = recover(self.path, self.src)
        self.assertEqual(result["status"], "verified")
        self.assertEqual(result["pages"], COMPLETE_SIZE)

    def test_resealed_wrong_page_blocked_without_append(self):
        self.checkpoint(damage=True)
        before = self.path.read_bytes()
        with self.assertRaisesRegex(ValueError, "diverges"):
            recover(self.path, self.src)
        self.assertEqual(self.path.read_bytes(), before)

    def test_unsupported_boundary_blocked_without_reset(self):
        self.checkpoint(count=STEP-1)
        before = self.path.read_bytes()
        with self.assertRaisesRegex(ValueError, "Unsupported cursor"):
            recover(self.path, self.src)
        self.assertEqual(self.path.read_bytes(), before)

    def test_reassignment_and_missing_journal_blocked(self):
        with self.assertRaises(sqlite3.OperationalError):
            recover(self.path, self.src)
        self.assertFalse(self.path.exists())
        self.checkpoint()
        saved = self.path.read_bytes()
        with self.assertRaises(ValueError):
            recover(self.path, replace(self.src, assignment="D"*64))
        self.assertEqual(self.path.read_bytes(), saved)

    def test_committed_late_duplicate_remains_a_conflict(self):
        seed(self.path, self.src, omit=1)
        resume(self.path, self.src)
        result = recover(self.path, self.src)
        self.assertEqual(result["status"], "conflict")
        for mode in result["modes"]:
            self.assertEqual(mode["versions"], [[1, 2]])
            self.assertIsNone(mode["full_ticks"])

    def test_corrupt_completed_journal_not_reported_ready(self):
        seed(self.path, self.src)
        recover(self.path, self.src)
        with closing(connect(self.path)) as db, db:
            db.execute("UPDATE pages SET body='bad' WHERE seq=?", (MID,))
        saved = self.path.read_bytes()
        with self.assertRaisesRegex(ValueError, "changed page"):
            recover(self.path, self.src)
        self.assertEqual(self.path.read_bytes(), saved)

    def test_reject_invalid_roles_before_spawning(self):
        for args in (((self.src, self.src), None, None), ((self.src,), "writing", 1),
                     ((self.src,), "unknown", 0)):
            with self.assertRaises(ValueError):
                run_workers(self.root, *args)
        with self.assertRaises(ValueError):
            compare(tuple(source(i) for i in range(9)))
        self.assertFalse(list(self.root.iterdir()))
