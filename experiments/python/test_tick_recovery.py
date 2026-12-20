"""TICKS-03. Artificial quotes, no terminal or private test files."""
from contextlib import closing
from dataclasses import replace
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from test_journal_report import CAT, encode, fixture
from tick_recovery import (COMPLETE_SIZE, CUT, FIRST, LAST, OVERLAP, PREFIX_SIZE, Source,
                           connect, records, recover_all, released, resume, seed, store, windows)
from tick_recovery_report import trial


def source(role=0):
    def tick(t, flags="6"):
        return (t, "100", "101", "0", flags, "0", "0")
    rows = (tick(FIRST), tick(FIRST), tick(CUT-OVERLAP), tick(CUT), tick(CUT+1), tick(LAST))
    return Source(role, f"S{role}", "C"*64, rows, rows)


class HandoffTests(unittest.TestCase):
    def test_retired_verdict_is_not_a_source(self):
        chosen = released(*encode(fixture()), CAT)
        self.assertEqual(len(chosen), 10)
        self.assertEqual(chosen[0], ("2_0_0", 10))
        self.assertTrue(all(tag.startswith("2_") and token >= 10 for tag, token in chosen.values()))

    def test_missing_release_and_resealed_stale_token_are_rejected(self):
        actions = fixture()
        with self.assertRaises(ValueError):
            released(*encode(actions[:-1]), CAT)
        actions[12][5] = 2
        with self.assertRaises(ValueError):
            released(*encode(actions), CAT)

    def test_inclusive_overlap_and_both_polling_grids(self):
        steps = list(windows(CUT+1, LAST))
        self.assertEqual(steps[0], (0, CUT-2000, CUT+250))
        self.assertEqual(steps[4], (1, CUT-2000, CUT+1000))
        self.assertEqual([sum(m == i for m, _, _ in steps) for i in (0, 1)], [600, 150])
        self.assertEqual((PREFIX_SIZE, COMPLETE_SIZE), (751, 1505))

    def test_late_tick_at_inclusive_left_edge(self):
        result = trial([source()], late=(0, 2))[0]
        self.assertEqual(result["status"], "conflict")
        for mode in result["modes"]:
            self.assertEqual(mode["versions"], [[0, 1]])
            self.assertEqual(mode["detected"], ("I", CUT-FIRST+mode["period"]))
            self.assertEqual(mode["confirmed_ms"], CUT-2000-FIRST-1)
            self.assertIsNone(mode["full_ticks"])

    def test_missing_identical_copy_before_overlap_requires_full_check(self):
        result = trial([source()], late=(0, 1))[0]
        for mode in result["modes"]:
            self.assertEqual(mode["detected"], ("R", LAST-FIRST))
            self.assertEqual(mode["versions"], [[1, 2]])
            self.assertEqual(mode["confirmed_ms"], -1)
            self.assertIsNone(mode["full_ticks"])


class IsolationTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root/"0.sqlite"
        self.src = source()
        seed(self.path, self.src)

    def run_one(self, src=None):
        src = src or self.src
        return recover_all(self.root, [src])[src.role]

    def test_repeated_recovery_does_not_append_or_reset(self):
        result = self.run_one()
        self.assertEqual(result["status"], "verified")
        self.assertEqual([m["full_ticks"] for m in result["modes"]], [6, 6])
        saved = self.path.read_bytes()
        self.assertEqual(self.run_one(), result)
        self.assertEqual(self.path.read_bytes(), saved)
        with self.assertRaises(FileExistsError):
            seed(self.path, self.src)

    def test_swapped_symbol_or_generation_rejected_without_writing(self):
        saved = self.path.read_bytes()
        for src in (replace(self.src, assignment="D"*64), replace(self.src, symbol="S2")):
            self.assertEqual(self.run_one(src)["status"], "blocked")
            self.assertEqual(saved, self.path.read_bytes())

    def test_missing_journal_not_recreated_and_other_symbol_progresses(self):
        results = recover_all(self.root, [source(1), self.src])
        self.assertEqual(results[1]["status"], "blocked")
        self.assertFalse((self.root/"1.sqlite").exists())
        self.assertEqual(results[0]["status"], "verified")

    def test_busy_journal_defers_only_its_own_streams(self):
        seed(self.root/"1.sqlite", source(1))
        with closing(connect(self.path)) as writer:
            writer.execute("BEGIN IMMEDIATE")
            results = recover_all(self.root, [self.src, source(1)])
            self.assertEqual(results[0]["status"], "blocked")
            self.assertEqual(results[1]["status"], "verified")
        self.assertEqual(self.run_one()["status"], "verified")

    def test_fault_with_valid_chain_but_wrong_schedule(self):
        batch = list(records(self.src, 0, FIRST-1))
        batch[1] = "1" + batch[1][1:]
        with closing(connect(self.path)) as db, db:
            db.execute("DELETE FROM pages")
            store(db, 0, "", batch)
        self.assertEqual(self.run_one()["status"], "blocked")

    def test_rollback_of_failed_continuation_does_not_move_cursor(self):
        with closing(connect(self.path)) as db, db:
            db.execute("CREATE TRIGGER stop BEFORE INSERT ON pages WHEN NEW.seq=760 "
                       "BEGIN SELECT RAISE(ABORT,'interrupt'); END")
        with self.assertRaisesRegex(sqlite3.IntegrityError, "interrupt"):
            resume(self.path, self.src)
        with closing(connect(self.path)) as db, db:
            self.assertEqual(db.execute("SELECT seq,(SELECT COUNT(*) FROM pages) FROM head").fetchone(),
                             (751, 751))
            db.execute("DROP TRIGGER stop")
        self.assertEqual(self.run_one()["status"], "verified")

    def test_completed_file_is_revalidated(self):
        self.assertEqual(self.run_one()["status"], "verified")
        with closing(connect(self.path)) as db, db:
            db.execute("UPDATE pages SET body=body||'!' WHERE seq=1505")
        self.assertEqual(self.run_one()["status"], "blocked")

    def test_damaged_journal_never_masks_another_symbol(self):
        results = trial([self.src, source(1)], damage=0)
        self.assertEqual((results[0]["status"], results[1]["status"]), ("blocked", "verified"))
