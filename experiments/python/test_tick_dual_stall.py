"""TICKS-21. Physical occupancy and admission are checked independently."""
from contextlib import ExitStack
from dataclasses import replace
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from fence_restart import Coordinator, acquire, busy, initialize, locked
from tick_anchor_store import load, transfer
from tick_deferred_profile import hashes
from tick_dual_stall import SCOPE, denied, label, prepare, report, retire, retire_split
from tick_stall import CRASH


class DualStallTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        root = Path(stack.enter_context(TemporaryDirectory()))
        self.folder = root/"queue"
        self.folder.mkdir()
        initialize(self.folder, SCOPE)
        lock = stack.enter_context(locked(self.folder, "leader", SCOPE))
        self.leader = Coordinator(self.folder, SCOPE, 1, lock)
        self.proc = Mock(exitcode=CRASH)
        self.proc.is_alive.return_value = False

    def assign(self):
        (files, _, sources, _), = prepare(self.folder.parent, 1)
        pending = load(files[2])
        with acquire(self.folder, SCOPE, 1, label(sources[0].symbol, pending)) as grant:
            return grant, files, sources[0], pending

    def test_logical_occupancy_survives_both_physical_releases(self):
        with acquire(self.folder, SCOPE, 1, "X@1"):
            with acquire(self.folder, SCOPE, 1, "Y@1"):
                self.assertEqual(busy(self.folder, SCOPE), (True, True))
                denied(self.folder, "third")
        self.assertEqual(busy(self.folder, SCOPE), (False, False))
        denied(self.folder, "third")

    def test_wrong_grant_and_unproven_death_do_not_move_confirmation(self):
        grant, files, src, pending = self.assign()
        saved = hashes(files)
        for invalid in (replace(grant, symbol="T@1"), replace(grant, generation=2),
                        replace(grant, slot=1)):
            with self.assertRaises(ValueError):
                retire(self.folder, self.leader, invalid, files, src, pending, self.proc)
        self.proc.is_alive.return_value = True
        with self.assertRaisesRegex(ValueError, "No proof"):
            retire(self.folder, self.leader, grant, files, src, pending, self.proc)
        self.assertEqual(hashes(files), saved)

    def test_second_retirement_does_not_increment_generation(self):
        assignment = self.assign()
        _, successor = retire(self.folder, self.leader, *assignment, self.proc)
        _, repeated = retire(self.folder, self.leader, *assignment, self.proc)
        self.assertEqual(repeated, successor)
        self.assertEqual(load(assignment[1][2]).generation, 2)

    def test_interruption_between_store_and_queue_fails_closed(self):
        grant, files, src, pending = self.assign()

        def cut(store, expected):
            transfer(store, expected)
            raise InterruptedError()

        with patch("tick_dual_stall.transfer", cut), self.assertRaises(InterruptedError):
            retire_split(self.folder, self.leader, grant, files, src, pending, self.proc)
        self.assertEqual(load(files[2]), replace(pending, generation=2))
        with self.assertRaisesRegex(ValueError, "Changed confirmation"):
            retire(self.folder, self.leader, grant, files, src, pending, self.proc)
        with locked(self.folder, "state", SCOPE) as db:
            self.assertEqual(db.execute("SELECT slot,symbol,done FROM work").fetchall(),
                             [(grant.slot, grant.symbol, 0)])
            self.assertEqual(db.execute("SELECT * FROM ready").fetchall(), [])

    @unittest.skipUnless(sys.platform == "win32" or sys.platform.startswith("linux"), "RSS sampler")
    def test_both_release_orders_with_real_writers(self):
        rows = report(4)
        self.assertEqual([r["generations"] for r in rows], [[2, 1], [1, 2]])
        for i, row in enumerate(rows):
            self.assertEqual(row["admissions"], [2, i, 3])
            self.assertEqual(row["reused_slot"], i)
            self.assertEqual((row["peers"], row["ready"], row["busy_checks"]), (2, 4, 4))
