"""TICKS-11. No terminal, credentials or external data."""
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tick_anchors import (DifferentBranch, IncompletePlan, InvalidAnchor, JournalBehind,
                          MissingAnchor, advance_anchor, initial_anchor)
from tick_anchors_report import branch, report, save, source, start
from tick_recovery import connect
from tick_version_metrics_report import fixture
from tick_versions import observe, sealed_view
from tick_witness import resume_checked


class AnchorTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)

    def test_isolation_and_rollback_limit(self):
        results = report()
        self.assertEqual(len(results), 10)
        self.assertEqual(results["pair_only"], results["all_rollback"])
        self.assertEqual(results["pair_rollback"]["eligible"], ["peer"])
        self.assertEqual(results["confirmed"]["eligible"], ["before", "peer"])
        self.assertEqual(sum(r["eligible"] == ["peer"] for r in results.values()), 6)

    def test_prefix_required_for_explicit_advance(self):
        journal = start(self.folder, "main", source())
        old = initial_anchor(journal)
        observe(*journal[:2], source("4"))
        observe(*journal)
        head = advance_anchor(journal, old)
        self.assertEqual((old.count, head.count), (1, 3))
        self.assertEqual(advance_anchor(journal, head), head)
        with self.assertRaises(InvalidAnchor):
            initial_anchor(journal)
        other = branch(self.folder, "other", ["2", "6"])
        other_head = advance_anchor(other, old)
        self.assertEqual(other_head.count, head.count)
        self.assertNotEqual(other_head.seal, head.seal)
        for flag in (None, "4"):
            if flag:
                observe(*other[:2], source(flag))
                observe(*other)
            with self.assertRaises(DifferentBranch):
                advance_anchor(other, head)

    def test_missing_invalid_or_future_anchor_cannot_reset(self):
        journal = start(self.folder, "main", source())
        old = initial_anchor(journal)
        saved = save(journal)
        with self.assertRaises(MissingAnchor):
            advance_anchor(journal, None)
        with self.assertRaises(JournalBehind):
            advance_anchor(journal, replace(old, count=2))
        with self.assertRaises(DifferentBranch):
            advance_anchor(journal, replace(old, seal=bytes(32)))
        for invalid in (False, replace(old, binding="other"), replace(old, count=0),
                        replace(old, count=True), replace(old, seal=b"")):
            with self.assertRaises(InvalidAnchor):
                advance_anchor(journal, invalid)
        self.assertEqual(saved, save(journal))

    def test_plan_and_initial_snapshot_bound_to_chain(self):
        journal = start(self.folder, "main", source())
        old = initial_anchor(journal)
        for i, initial in enumerate((source(), source("2"))):
            pair = fixture(self.folder, str(i), initial)
            resume_checked(*pair, source("4"))
            observe(*pair, source())
            with self.assertRaises(DifferentBranch):
                advance_anchor((*pair, source()), old)

    def test_no_anchor_for_missing_plan_body(self):
        pair = fixture(self.folder, "main", source())

        def stop(phase):
            if phase == "planned":
                raise InterruptedError()

        with self.assertRaises(InterruptedError):
            resume_checked(*pair, source("4"), stop)
        observe(*pair, source())
        with self.assertRaises(IncompletePlan):
            initial_anchor((*pair, source()))

    def test_corruption_checked_even_with_matching_guard(self):
        journal = start(self.folder, "main", source())
        old = initial_anchor(journal)
        with closing(connect(journal[0])) as db, db:
            db.execute("UPDATE arrivals SET body='-' WHERE n=1")
        with self.assertRaisesRegex(ValueError, "Changed arrival"):
            advance_anchor(journal, old)

    def test_stale_input_and_reopening(self):
        journal = start(self.folder, "main", source())
        old = initial_anchor(journal)
        observe(*journal)
        self.assertEqual(advance_anchor(journal, old), old)
        state, verdict, seals = sealed_view(*journal)
        self.assertEqual(seals, (old.seal,))
        self.assertEqual(state.confirmed, verdict["confirmed"])
        observe(*journal[:2], source("4"))
        with self.assertRaisesRegex(ValueError, "Newest observation unavailable"):
            advance_anchor(journal, old)
