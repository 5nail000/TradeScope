"""TICKS-20. Controlled writer pauses, no terminal or persistent data."""
import sqlite3
import sys
import unittest
from unittest.mock import Mock, patch

from tick_stall import CRASH, dispatch, join_writer, locked, report


class StallTests(unittest.TestCase):
    def test_timeout_and_wrong_exit_are_not_proof(self):
        for alive, code in ((True, None), (False, None), (False, 0), (False, 1)):
            with self.subTest(alive=alive, code=code):
                proc = Mock(exitcode=code)
                proc.is_alive.return_value = alive
                with self.assertRaisesRegex(ValueError, "No proof"):
                    join_writer(proc, CRASH)
                proc.join.assert_called_once()
                proc.terminate.assert_not_called()
        proc = Mock(exitcode=CRASH)
        proc.is_alive.return_value = False
        self.assertGreater(join_writer(proc, CRASH), 0)

    def test_unrelated_error_is_not_evidence_of_a_lock(self):
        failure = sqlite3.OperationalError("Missing proof file")
        failure.sqlite_errorcode = sqlite3.SQLITE_CANTOPEN
        with patch("tick_stall.transfer", side_effect=failure):
            with self.assertRaises(sqlite3.OperationalError):
                locked((None, None, None), None)

    def test_early_handoff_is_rejected(self):
        with patch("tick_stall.transfer", return_value=object()):
            with self.assertRaisesRegex(AssertionError, "Transferred"):
                locked((None, None, None), None)

    def test_invalid_scenario_does_not_spawn(self):
        with patch("tick_stall.process") as spawn:
            with self.assertRaises(ValueError):
                dispatch([None]*3, None, None, {}, "unknown")
            with self.assertRaises(ValueError):
                dispatch([None]*2, None, None, {}, "crash")
            spawn.assert_not_called()

    @unittest.skipUnless(sys.platform == "win32" or sys.platform.startswith("linux"), "RSS sampler")
    def test_three_instruments_and_recovery_after_exit(self):
        outcome = report(3)
        self.assertEqual(outcome["resume"]["generation"], 1)
        self.assertEqual(outcome["crash"]["generation"], 2)
        self.assertIsNone(outcome["resume"]["after_exit_ms"])
        self.assertGreater(outcome["crash"]["after_exit_ms"], 0)
        for row in outcome.values():
            self.assertEqual((row["peers"], row["busy_checks"], row["arrivals"]), (2, 2, 3))
            self.assertGreaterEqual(row["held_ms"], row["peers_ms"])
