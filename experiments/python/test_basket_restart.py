"""Resume a fresh interpreter or connection without the pre-cut raw frames."""
from contextlib import closing
from dataclasses import replace
from decimal import Decimal as D
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from basket_cases import frames, run, trade
from basket_lab import Frame, Quote
from basket_restart import Journal, confirmed
from restart_cases import POLICY, demo, plan, revised, verify
from test_grid_properties import make_case


class RestartTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "restart.db"
        self.rows = frames()

    def save(self, *cuts):
        with closing(Journal(self.path)) as journal:
            journal.record(self.rows)
            for cut in cuts:
                journal.resume(plan(self.rows[:cut]), save=True)

    def test_all_marks_and_windows(self):
        result = demo()
        self.assertEqual(len(result["boundaries"]), 9)
        self.assertEqual(sum(r["periods"] for r in result["boundaries"]), 324)
        at_exit = result["boundaries"][3]
        self.assertEqual(at_exit["lots"], {"Grid BUY":D("2.6"), "Grid SELL":1, "Trend BUY":1})
        self.assertEqual((at_exit["before"],at_exit["final"],at_exit["drawdown"]), (400,154,516))
        # The 400 peak precedes the fee. The amended trough is -119.
        self.assertEqual(result["correction"], dict(restored=3, applied=6, result=151, drawdown=519))

    def test_interpreter_crash_either_side_of_commit(self):
        self.save(3)
        worker = """
import os, sys
from basket_restart import Journal
from restart_cases import frames, plan
db = Journal(sys.argv[1])
crash = lambda: os._exit(47)
db.resume(plan(frames()[:4]), save=True, before_commit=crash if sys.argv[2]=='before' else None)
crash()
"""
        for point, expected in (("before",3),("after",4)):
            child = subprocess.run([sys.executable,"-c",worker,str(self.path),point],
                                   cwd=Path(__file__).parent, timeout=15, capture_output=True)
            self.assertEqual(child.returncode, 47, child.stderr)
            with closing(Journal(self.path)) as j:
                self.assertEqual(j.db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
                resumed = j.resume(plan(self.rows))
                self.assertEqual(resumed.restored, expected)
                self.assertEqual(resumed.report, run())

    def test_correction_in_prefix_needs_previous_history(self):
        self.save(4,8)
        updated = revised(self.rows)
        with closing(Journal(self.path)) as j:
            amended = plan(updated, revisions={300:1})
            with self.assertRaisesRegex(ValueError, "Missing"):
                j.resume(amended, save=True)
            self.assertEqual(j.db.execute("SELECT COUNT(*) FROM snapshots").fetchone()[0], 2)
            j.record(updated)
            fresh = j.resume(amended, save=True)
            self.assertEqual((fresh.restored, fresh.report), (0,run(updated)))
            self.assertEqual(j.resume(plan(self.rows)).report, run())
            identical = j.resume(plan(updated, revisions={300:2}))
            self.assertEqual(identical.restored, 0)

    def test_fallback_damaged_snapshot_and_journal(self):
        self.save(2,4)
        head = plan(self.rows[:4]).links()[-1]
        with closing(Journal(self.path)) as j:
            with j.db as db:
                db.execute("UPDATE snapshots SET body=? WHERE head=?", (b"damaged",head))
            result = j.resume(plan(self.rows))
            self.assertEqual((result.restored,result.report), (2,run()))
            with j.db as db:
                db.execute("UPDATE frames SET body=?", (b"damaged",))
            with self.assertRaisesRegex(ValueError, "damaged"):
                j.resume(plan(self.rows), save=True)

    def test_unknown_initial_inventory_and_policy(self):
        self.save(4)
        with closing(Journal(self.path)) as j:
            for proof in (None,False,1):
                with self.assertRaisesRegex(ValueError, "Unknown initial"):
                    j.resume(confirmed(POLICY,self.rows,flat_start=proof))
            with self.assertRaisesRegex(ValueError, "Unmatched"):
                j.resume(plan(self.rows[3:]))
            with self.assertRaisesRegex(ValueError, "foreign"):
                j.resume(confirmed(replace(POLICY,account="other"),self.rows,flat_start=True))
            for policy in (replace(POLICY,rule="new"),replace(POLICY,max_age_ms=50),
                           replace(POLICY,contracts=(("X",D(10)),("Y",D(100))))):
                self.assertEqual(j.resume(confirmed(policy,self.rows,flat_start=True)).restored, 0)

    def test_partial_gap_and_expired_quote(self):
        self.rows[3] = replace(self.rows[3],gaps=("Y",))
        self.rows[4] = replace(self.rows[4],quotes={})
        self.rows[5] = replace(self.rows[5],quotes={})
        data = verify(self.rows,self.root)
        self.assertTrue(all(r["drawdown"] is None for r in data))
        self.assertEqual(data[-1]["final"], 154)
        self.assertIsNone(data[5]["before"])

    def test_duplicate_ticket_after_restart(self):
        self.save(4)
        self.rows[4] = replace(self.rows[4],fills=self.rows[3].fills)
        with closing(Journal(self.path)) as j:
            j.record(self.rows)
            with self.assertRaisesRegex(ValueError, "Conflicting execution"):
                j.resume(plan(self.rows),save=True)
            self.assertEqual(j.resume(plan(frames())).report,run())

    def test_new_cycle_and_same_ms_order(self):
        self.rows.append(Frame(900,{"X": Quote(900,D(99),D(100))},
                               (trade("10","new","BUY","1",100),)))
        self.save(9)
        with closing(Journal(self.path)) as j:
            report = j.resume(plan(self.rows)).report
            self.assertEqual(report,run(self.rows))
            self.assertEqual(report["cycles"][-1]["cycle"],2)
            self.rows[-1] = replace(self.rows[-1], ordered=False)
            j.record(self.rows)
            with self.assertRaisesRegex(ValueError,"ordered"):
                j.resume(plan(self.rows))

    def test_seeded_checkpoints_and_oracle(self):
        with closing(Journal(self.path)) as j:
            for seed in range(250):
                with self.subTest(seed=seed):
                    rows, oracle = make_case(seed)
                    cut = 1 + seed%(len(rows)-1)
                    j.record(rows)
                    j.resume(plan(rows[:cut]),save=True)
                    result = j.resume(plan(rows))
                    self.assertGreaterEqual(result.restored,cut)
                    self.assertEqual(result.report,run(rows))
                    self.assertEqual([x["total"] for x in result.report["timeline"]],
                                     [a+b for a,b in oracle])


if __name__ == "__main__":
    unittest.main()
