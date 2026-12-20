"""OVERVIEW-01. Synthetic checked postings, signed USD, pre-boundary marks."""
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from archive_lab import Archive, Controls
from history_projection import Projection
from overview_case import CATALOG, CLOSE, ENTRIES, GROUPS, OPEN, OWNERS, SCOPE, START, STOP, verify
from overview_lab import operations, overview


class OverviewTests(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.controls = Controls()
        self.archive = Archive(Path(work.name)/"history.db", self.controls)
        self.addCleanup(self.archive.close)
        self.path = Path(work.name)/"reports.db"
        self.projection = Projection(self.path)
        self.addCleanup(lambda: self.projection.close())
        self.assertEqual(verify(self.archive, self.controls)[1], "verified_archive")

    def snapshot(self, **kw):
        options = dict(groups=GROUPS, memberships=OWNERS, available_groups=CATALOG,
                       opening=OPEN, closing=CLOSE)
        return overview(self.projection, self.archive, SCOPE, START, START, STOP, **(options | kw))

    def details(self, response, selected=True):
        return operations(self.projection, SCOPE.account, response["snapshot_id"], selected=selected)["rows"]

    def test_account_and_group_union_without_tick_data(self):
        view = self.snapshot()
        self.assertEqual(view, self.snapshot(groups=("scalpers", "gold", "gold")))
        self.assertTrue(view["selection"]["overlap"])
        self.assertEqual([self.snapshot(groups=(g,))["selection"]["posted"] for g in GROUPS],
                         ["12.00", "23.00"])
        for section, expected in (("selection", ("15.00", "-30.00", "70.00", "85.00", 3)),
                                  ("account", ("20.00", "-30.00", "70.00", "90.00", 4))):
            self.assertEqual(tuple(view[section][k] for k in
                             ("posted", "floating_end", "floating_change", "contribution", "operations")),
                             expected)
        self.assertEqual([r["ticket"] for r in self.details(view)], ["D1", "D2", "D3"])
        self.assertEqual([r["ticket"] for r in self.details(view, False)], ["D1", "D2", "D3", "D4"])

    def test_no_opening_keeps_posted_and_end(self):
        s = self.snapshot(opening=None)["selection"]
        self.assertEqual((s["posted"], s["floating_end"], s["reason"]),
                         ("15.00", "-30.00", "missing_opening_mark"))
        self.assertIsNone(s["floating_change"])
        self.assertIsNone(s["contribution"])

    def test_gap_blocks_postings_but_not_independent_marks(self):
        self.controls.record(SCOPE, START, STOP+1, 2, "replacement", ENTRIES)
        view = self.snapshot()
        self.assertEqual(view["gaps"], [[START, STOP]])
        self.assertEqual(view["selection"]["floating_change"], "70.00")
        self.assertIsNone(view["account"]["posted"])
        self.assertEqual(view["selection"]["reason"], "unverified")
        self.assertIsNone(self.details(view))

    def test_corrected_commission_keeps_old_drilldown_after_reopen(self):
        old = self.snapshot()
        extra = replace(ENTRIES[0], revision=1, commission=-125)
        verify(self.archive, self.controls, (*ENTRIES, ENTRIES[0], extra), 2)
        revised = self.snapshot(memberships=OWNERS | {("lab", "D1", 1): GROUPS})
        self.assertNotEqual(old["snapshot_id"], revised["snapshot_id"])
        self.assertEqual(revised["selection"]["posted"], "13.75")
        self.projection.close()
        self.projection = Projection(self.path)
        for snapshot, rev, net, fee in ((old, 0, "20.00", "0.00"), (revised, 1, "18.75", "-1.25")):
            first = self.details(snapshot)[0]
            self.assertEqual((first["revision"], first["posted"], first["components"]["commission"]),
                             (rev, net, fee))

    def test_unknown_owner_does_not_change_account(self):
        view = self.snapshot(memberships=OWNERS | {("lab", "D1", 0): None})
        self.assertEqual(view["account"]["posted"], "20.00")
        self.assertEqual(view["selection"]["reason"], "unknown_membership")
        self.assertIsNone(self.details(view))
        self.assertEqual(len(self.details(view, False)), 4)

    def test_unknown_component_is_not_zero(self):
        changed = (replace(ENTRIES[0], commission=None), *ENTRIES[1:])
        verify(self.archive, self.controls, changed, 2)
        view = self.snapshot()
        self.assertEqual(view["issues"], [["D1", "unknown_component"]])
        self.assertIsNone(view["account"]["posted"])
        self.assertIsNone(self.details(view))

    def test_confirmed_empty_group_is_distinct_from_unknown_group(self):
        view = self.snapshot(groups=("empty",), available_groups=(*CATALOG, "empty"))
        self.assertEqual(view["selection"]["posted"], "0.00")
        self.assertEqual(self.details(view), [])
        with self.assertRaisesRegex(ValueError, "Unknown group"):
            self.snapshot(groups=("deleted",))

    def test_wrong_boundary_account_or_snapshot_never_falls_back(self):
        for mark in (replace(OPEN, account="other"), replace(OPEN, before_ms=STOP)):
            with self.assertRaises(ValueError):
                self.snapshot(opening=mark)
        with self.assertRaises(LookupError):
            operations(self.projection, "other", self.snapshot()["snapshot_id"])
        with self.assertRaises(LookupError):
            operations(self.projection, "lab", "expired")
