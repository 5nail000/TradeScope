"""TICKS-09. Only disposable snapshots, temporary files and our own test processes."""
from contextlib import closing
from dataclasses import replace
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from test_tick_late import EDGE, snapshot, tick
from tick_late_report import earlier
from tick_recovery import FIRST, LAST, connect
from tick_versions import observe, prepare
from tick_versions_report import case, interrupt, oracle
from tick_witness import resume_checked
from tick_witness_report import capture


class VersionTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/"ticks.sqlite"
        self.mark = Path(tmp.name)/"witness.sqlite"
        self.latest = snapshot([tick(FIRST), tick(EDGE-1), tick(EDGE-1), tick(EDGE), tick(LAST)])
        self.before = earlier(self.latest, {2, 3})
        self.middle = earlier(self.latest, {2})
        capture(self.path, self.mark, self.before)
        prepare(self.path, self.mark)

    def arrive(self, src):
        return observe(self.path, self.mark, src)

    def saved(self):
        return self.path.read_bytes(), self.mark.read_bytes()

    def test_digest_alone_never_confirms_reverted_history(self):
        result = case(self.before, self.middle, self.before, "writing", "recording")
        self.assertEqual(result["first"]["groups"], {})
        self.assertEqual(result["first"]["status"], "missing_plan")
        self.assertIsNone(result["first"]["through_ms"])
        self.assertEqual(result["returned"]["status"], "conflict")

    def test_committed_plan_recovered_when_source_reverts(self):
        result = case(self.before, self.middle, self.before, "pages", "recorded")
        self.assertEqual(result["first"]["groups"], {str(EDGE-FIRST): [0, 1]})
        self.assertEqual(result["first"]["through_ms"], EDGE-FIRST-1)

    def test_third_version_same_timestamp_survives_reopen(self):
        resume_checked(self.path, self.mark, self.middle)
        third = snapshot([tick(FIRST), tick(EDGE-1), tick(EDGE, "4"), tick(LAST)])
        result = self.arrive(third)
        self.assertEqual(result["conflicts"], oracle(self.before, self.middle, third))
        self.assertEqual(len(result["conflicts"][EDGE]), 3)
        self.assertIsNone(result["full_ticks"])
        saved = self.saved()
        self.assertEqual(self.arrive(third), result)
        self.assertEqual(self.saved(), saved)
        self.assertEqual(self.arrive(self.before)["conflicts"], result["conflicts"])
        self.assertEqual(self.arrive(third)["arrivals"], 3)

    def test_later_change_after_old_boundary_detected(self):
        resume_checked(self.path, self.mark, self.before)
        after = snapshot([*self.before.rows[:-1], tick(LAST, "4")])
        self.assertEqual(self.arrive(after)["confirmed"], LAST-1)
        result = self.arrive(self.before)
        self.assertEqual(result["status"], "conflict")
        self.assertIn(LAST, result["conflicts"])

    def test_unchanged_control_and_post_completion_crash(self):
        interrupt(self.path, self.mark, self.before, "planned")
        interrupt(self.path, self.mark, self.before, "completed")
        self.assertEqual(self.arrive(self.before),
                         dict(status="verified", confirmed=LAST, full_ticks=len(self.before.rows),
                              conflicts={}, arrivals=1))

    def test_single_file_rollback_cannot_erase_a_conflict(self):
        resume_checked(self.path, self.mark, self.before)
        self.arrive(self.before)
        old = self.saved()
        self.assertEqual(self.arrive(self.latest)["status"], "conflict")
        new = self.saved()
        for journal, witness in ((old[0], new[1]), (new[0], old[1])):
            self.path.write_bytes(journal)
            self.mark.write_bytes(witness)
            with self.assertRaisesRegex(ValueError, "arrival head"):
                self.arrive(self.before)
            self.assertEqual(self.saved(), (journal, witness))

    def test_torn_arrival_transaction_preserves_last_evidence(self):
        resume_checked(self.path, self.mark, self.middle)
        baseline = self.arrive(self.latest)
        interrupt(self.path, self.mark, self.before, "recording")
        self.assertEqual(self.arrive(self.latest), baseline)
        interrupt(self.path, self.mark, self.before, "recorded")
        self.assertEqual(self.arrive(self.before)["arrivals"], 2)

    def test_wrong_assignment_or_altered_arrival_fails_closed(self):
        resume_checked(self.path, self.mark, self.middle)
        self.arrive(self.latest)
        saved = self.saved()
        with self.assertRaises(ValueError):
            self.arrive(replace(self.latest, assignment="D"*64))
        self.assertEqual(self.saved(), saved)
        with closing(connect(self.path)) as db, db:
            db.execute("UPDATE arrivals SET body='-' WHERE n=1")
        with self.assertRaisesRegex(ValueError, "Changed arrival"):
            self.arrive(self.latest)

    def test_missing_head_and_open_plan_blocked(self):
        with self.assertRaisesRegex(ValueError, "Missing plan"):
            self.arrive(self.latest)
        resume_checked(self.path, self.mark, self.middle)
        with closing(connect(self.mark)) as db, db:
            db.execute("DELETE FROM arrival_head")
        with self.assertRaisesRegex(ValueError, "arrival head"):
            self.arrive(self.latest)
        absent = self.mark.with_name("absent.sqlite")
        with self.assertRaises(sqlite3.OperationalError):
            observe(self.path, absent, self.latest)
        self.assertFalse(absent.exists())
