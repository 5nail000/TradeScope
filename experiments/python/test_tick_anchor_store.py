"""Synthetic confirmation-store recovery, without terminal access."""
from contextlib import closing
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tick_anchor_store import StaleHead, confirm, evaluate_stored, load, provision, transfer
from tick_anchor_store_report import report
from tick_anchors import DifferentBranch, InvalidAnchor, MissingAnchor, read_anchored
from tick_anchors_report import EDGE, branch, source, start
from tick_excursions import Position
from tick_recovery import FIRST, connect


class StoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.folder = Path(tmp.name)
        cls.base = start(cls.folder, "base", source())
        cls.later = branch(cls.folder, "later", ["4", "6"])
        cls.other = branch(cls.folder, "other", ["2", "6"])

    def setUp(self):
        self.path = self.folder/(self._testMethodName+".sqlite")
        self.old = provision(self.path, self.base)

    def test_confirm_retries_without_second_write(self):
        head = confirm(self.path, self.later, self.old)
        saved = self.path.read_bytes()
        self.assertEqual(confirm(self.path, self.later, self.old), head)
        self.assertEqual(confirm(self.path, self.later, head), head)
        self.assertEqual(self.path.read_bytes(), saved)
        with self.assertRaises(FileExistsError):
            provision(self.path, self.base)

    def test_competing_branch_same_count(self):
        head = confirm(self.path, self.later, self.old)
        with self.assertRaises(StaleHead):
            confirm(self.path, self.other, self.old)
        with self.assertRaises(DifferentBranch):
            confirm(self.path, self.other, head)
        self.assertEqual(load(self.path), head)

    def test_handoff_invalidates_replay(self):
        head = confirm(self.path, self.later, self.old)
        next_head = transfer(self.path, head)
        with self.assertRaises(StaleHead):
            transfer(self.path, head)
        with self.assertRaises(StaleHead):
            confirm(self.path, self.later, self.old)
        self.assertEqual(load(self.path), next_head)

    def test_missing_database_does_not_bootstrap(self):
        absent = self.folder/"absent.sqlite"
        with self.assertRaises(sqlite3.OperationalError):
            load(absent)
        with self.assertRaises(sqlite3.OperationalError):
            confirm(absent, self.later, self.old)
        self.assertFalse(absent.exists())

    def test_corruption_cannot_be_overwritten(self):
        with closing(connect(self.path)) as db, db:
            db.execute("UPDATE confirmed SET generation=2")
        with self.assertRaises(InvalidAnchor):
            transfer(self.path, replace(self.old, generation=2))
        with self.assertRaises(InvalidAnchor):
            confirm(self.path, self.later, self.old)
        with closing(connect(self.path)) as db, db:
            db.execute("DELETE FROM confirmed")
        with self.assertRaises(MissingAnchor):
            load(self.path)

    def test_reader_rechecks_generation(self):
        def switch(journal, anchor):
            result = read_anchored(journal, anchor)
            transfer(self.path, self.old)
            return result

        pos = Position("p", "S", "SELL", Decimal(100), Decimal(1), FIRST, EDGE, 0, 0)
        with patch("tick_anchor_store.read_anchored", switch):
            result = evaluate_stored([pos], {"p": "one"}, {"S": self.base}, {"S": self.path})
        self.assertEqual(result["coverage"]["S"]["error"], "StaleHead")
        self.assertFalse(result["eligible"])
        self.assertIsNone(result["groups"][0]["mae"])

    def test_failed_update_rolls_back(self):
        def stop(phase):
            if phase == "updated":
                raise InterruptedError()
        with self.assertRaises(InterruptedError):
            confirm(self.path, self.later, self.old, stop)
        self.assertEqual(load(self.path), self.old)

    def test_crashes_and_delayed_processes(self):
        cases = report()
        stages = [cases[k] for k in ("before_update", "updated", "committed")]
        self.assertEqual([x["recovered"] for x in stages], [1, 1, 3])
        self.assertEqual([x["peer_generation"] for x in stages], [2, 3, 4])
        self.assertTrue(all(x["retry"] == "conflict" for x in stages))
        self.assertEqual(cases["handoff"]["retained"], 1)
        self.assertEqual(cases["race"]["retained"], 5)
