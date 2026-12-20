"""TICKS-08. Only child processes and temporary synthetic files may be interrupted."""
from contextlib import closing
from dataclasses import replace
from multiprocessing import get_context, parent_process
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from test_tick_late import EDGE, snapshot, tick
from tick_late_report import earlier
from tick_parallel import MID
from tick_recovery import COMPLETE_SIZE, FIRST, LAST, connect, seed
from tick_witness import DONE, OPEN, PLANNED, enroll, read_mark, resume_checked
from tick_witness_report import capture


def stop_child(path, mark, src, point):
    if parent_process() is None:
        raise RuntimeError("child required")

    def cut(stage):
        if point == stage:
            os._exit(84)

    resume_checked(path, mark, src, cut)


class WitnessTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root/"ticks.sqlite"
        self.mark = self.root/"mark.sqlite"
        self.current = snapshot([tick(FIRST), tick(EDGE-1), tick(EDGE-1), tick(EDGE), tick(LAST)])
        self.prior = earlier(self.current, {2, 3})
        capture(self.path, self.mark, self.prior)

    def cut(self, point):
        proc = get_context("spawn").Process(target=stop_child,
                                             args=(self.path, self.mark, self.current, point))
        proc.start()
        try:
            proc.join(25)
            self.assertEqual(proc.exitcode, 84)
        finally:
            if proc.is_alive():
                proc.terminate()
                proc.join()
            proc.close()

    def state(self):
        with closing(connect(self.mark)) as mark, closing(connect(self.path)) as db:
            db.execute("BEGIN IMMEDIATE")
            return read_mark(mark, self.current)[0], db.execute("SELECT seq FROM head").fetchone()[0]

    def test_four_crash_boundaries_and_same_continuation(self):
        self.assertEqual(self.state(), (OPEN, MID))
        for point, expected in (("planned", (PLANNED, MID)), ("writing", (PLANNED, MID)),
                                ("pages", (PLANNED, COMPLETE_SIZE)), ("done", (DONE, COMPLETE_SIZE))):
            self.cut(point)
            self.assertEqual(self.state(), expected)
        before, final = resume_checked(self.path, self.mark, self.current)
        self.assertEqual(before.rows, self.prior.rows[:-1])
        self.assertEqual(final["status"], "conflict")
        for mode in final["modes"]:
            self.assertEqual(mode["versions"], [[1, 2], [0, 1]])
            self.assertIsNone(mode["full_ticks"])

    def test_intact_older_file_blocked_after_completion(self):
        saved = self.path.read_bytes()
        resume_checked(self.path, self.mark, self.current)
        self.path.write_bytes(saved)
        with self.assertRaisesRegex(ValueError, "rollback"):
            resume_checked(self.path, self.mark, self.current)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(self.state(), (DONE, MID))

    def test_rollback_to_first_phase_is_not_a_valid_checkpoint(self):
        stale = self.root/"stale.sqlite"
        seed(stale, self.prior)
        saved = stale.read_bytes()
        with self.assertRaisesRegex(ValueError, "Unsupported journal boundary"):
            resume_checked(stale, self.mark, self.current)
        self.assertEqual(stale.read_bytes(), saved)

    def test_different_consistent_prefix_blocked(self):
        other = self.root/"other.sqlite"
        capture(other, self.root/"other-mark.sqlite", self.current)
        saved = other.read_bytes()
        with self.assertRaisesRegex(ValueError, "Independent prefix mismatch"):
            resume_checked(other, self.mark, self.current)
        self.assertEqual(other.read_bytes(), saved)

    def test_missing_and_corrupt_mark_are_not_reseeded(self):
        absent = self.root/"absent.sqlite"
        saved = self.path.read_bytes()
        with self.assertRaises(sqlite3.OperationalError):
            resume_checked(self.path, absent, self.current)
        self.assertFalse(absent.exists())
        with closing(connect(self.mark)) as db, db:
            db.execute("UPDATE witness SET value=zeroblob(length(value))")
        with self.assertRaises(ValueError):
            resume_checked(self.path, self.mark, self.current)
        with self.assertRaises(FileExistsError):
            enroll(self.mark, self.prior)
        self.assertEqual(saved, self.path.read_bytes())

    def test_reassignment_and_damaged_page_blocked(self):
        for changed in (replace(self.current, assignment="D"*64), replace(self.current, symbol="XX"),
                        replace(self.current, role=2)):
            with self.assertRaisesRegex(ValueError, "assignment"):
                resume_checked(self.path, self.mark, changed)
        with closing(connect(self.path)) as db, db:
            db.execute("UPDATE pages SET body='bad' WHERE seq=7")
        with self.assertRaisesRegex(ValueError, "changed page"):
            resume_checked(self.path, self.mark, self.current)
        self.assertEqual(self.state(), (OPEN, MID))

    def test_pending_continuation_cannot_be_replaced(self):
        self.cut("planned")
        with self.assertRaisesRegex(ValueError, "Different planned"):
            resume_checked(self.path, self.mark, self.prior)
        self.assertEqual(self.state(), (PLANNED, MID))
        self.assertEqual(resume_checked(self.path, self.mark, self.current)[1]["status"], "conflict")

    def test_stale_open_mark_cannot_adopt_unplanned_tail(self):
        saved = self.mark.read_bytes()
        resume_checked(self.path, self.mark, self.current)
        self.mark.write_bytes(saved)
        with self.assertRaisesRegex(ValueError, "Unplanned completed"):
            resume_checked(self.path, self.mark, self.current)

    def test_paired_rollback_is_outside_detection(self):
        journal, witness = self.path.read_bytes(), self.mark.read_bytes()
        resume_checked(self.path, self.mark, self.current)
        self.path.write_bytes(journal)
        self.mark.write_bytes(witness)
        self.assertEqual(self.state(), (OPEN, MID))
        self.assertEqual(resume_checked(self.path, self.mark, self.prior)[1]["status"], "verified")
