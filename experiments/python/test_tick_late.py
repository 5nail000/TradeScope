"""TICKS-06. Synthetic snapshots only. No terminal, real ticks or network."""
from contextlib import closing
from dataclasses import replace
from itertools import islice
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tick_late import BOUNDARY, resume_late
from tick_late_report import check_trace, earlier
from tick_parallel import MID, STEP
from tick_recovery import (CUT, FIRST, LAST, OVERLAP, Source, connect, records, restore,
                           seed, store, verify)

EDGE = BOUNDARY-OVERLAP


def tick(stamp, flags="6"):
    return (stamp, "100", "101", "0", flags, "0", "0")


def snapshot(rows):
    return Source(0, "S", "A"*64, tuple(rows), tuple(rows))


class LateTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/"0.sqlite"
        self.after = snapshot([tick(FIRST), tick(EDGE-1), tick(EDGE-1), tick(EDGE),
                               tick(BOUNDARY), tick(BOUNDARY+1), tick(LAST)])
        self.before = earlier(self.after, {2, 3})

    def checkpoint(self, before):
        seed(self.path, before)
        with closing(connect(self.path)) as db, db:
            seq, seal = db.execute("SELECT seq,hash FROM head").fetchone()
            store(db, seq, seal, islice(records(before, 1, CUT), STEP))
            self.assertEqual(db.execute("SELECT seq FROM head").fetchone(), (MID,))

    def test_inclusive_edge_then_earlier_duplicate(self):
        self.checkpoint(self.before)
        result, trace = resume_late(self.path, self.before, self.after)
        check_trace(trace, {EDGE-1, EDGE})
        self.assertEqual([x["confirmed_ms"] for x in trace],
                         [EDGE-FIRST-1]*2 + [EDGE-FIRST-2]*2)
        for mode in result["modes"]:
            self.assertEqual(mode["versions"], [[1, 2], [0, 1]])
            self.assertIsNone(mode["full_ticks"])
        original = self.path.read_bytes()
        self.assertEqual(resume_late(self.path, self.before, self.after), (result, trace))
        self.assertEqual(original, self.path.read_bytes())

    def test_right_edge_included_future_changes_are_not_conflicts(self):
        before = earlier(self.after, {4})
        self.checkpoint(before)
        result, trace = resume_late(self.path, before, self.after)
        check_trace(trace, {BOUNDARY})
        self.assertEqual(result["modes"][0]["conflicts_ms"], [BOUNDARY-FIRST])

    def test_only_future_changed(self):
        before = snapshot(self.after.rows[:-2])
        self.checkpoint(before)
        result, trace = resume_late(self.path, before, self.after)
        self.assertEqual(result["status"], "verified")
        self.assertEqual(trace, [])

    def test_equal_counts_and_prices_preserve_different_flags_and_order(self):
        before = snapshot((tick(FIRST), tick(EDGE), tick(EDGE, "4"), tick(LAST)))
        after = snapshot((tick(FIRST), tick(EDGE, "4"), tick(EDGE), tick(LAST)))
        self.checkpoint(before)
        result, _ = resume_late(self.path, before, after)
        self.assertEqual(result["status"], "conflict")
        with closing(connect(self.path, "ro")) as db:
            states, _ = restore(db, after, True)
            for state in states:
                self.assertEqual(state.conflicts[EDGE], {before.rows[1:3], after.rows[1:3]})

    def test_disappearing_tick_also_blocks_full_path(self):
        self.checkpoint(self.after)
        result, trace = resume_late(self.path, self.after, self.before)
        self.assertEqual(result["status"], "conflict")
        check_trace(trace, {EDGE, EDGE-1})

    def test_wrong_assignment_or_witness_does_not_replace_checkpoint(self):
        self.checkpoint(self.before)
        saved = self.path.read_bytes()
        for old, new in ((self.after, self.after), (self.before, replace(self.after, assignment="B"*64)),
                         (self.before, replace(self.after, reference=self.before.rows))):
            with self.assertRaises(ValueError):
                resume_late(self.path, old, new)
            self.assertEqual(self.path.read_bytes(), saved)

    def test_failed_tail_does_not_publish_or_advance(self):
        self.checkpoint(self.before)
        def cut():
            raise InterruptedError("synthetic stop")
        with self.assertRaises(InterruptedError):
            resume_late(self.path, self.before, self.after, cut)
        with closing(connect(self.path, "ro")) as db:
            self.assertEqual(db.execute("SELECT seq FROM head").fetchone(), (MID,))
            self.assertEqual(db.execute("SELECT COUNT(*) FROM pages").fetchone(), (MID,))
        with self.assertRaises(ValueError):
            verify(self.path, self.after)
        self.assertEqual(resume_late(self.path, self.before, self.after)[0]["status"], "conflict")

    def test_new_witness_cannot_hide_previous_conflict(self):
        self.checkpoint(self.before)
        resume_late(self.path, self.before, self.after)
        saved = self.path.read_bytes()
        with self.assertRaisesRegex(ValueError, "Snapshot and journal disagree"):
            resume_late(self.path, self.after, self.after)
        self.assertEqual(saved, self.path.read_bytes())
