"""Recover missing observations without promoting an unobserved quote path."""
from contextlib import closing
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from basket_cases import run, frames
from basket_restart import Journal
from flow_lab import START, opened
from grid_flow import LEDGER, deliver, marks, packet, project
from outage_cases import OUTAGE, demo, exercise, missing_quotes
from risk_window import window


class OutageTests(unittest.TestCase):
    def test_two_independent_recoveries(self):
        data = demo()
        self.assertEqual(data["partial"],dict(quality="partial",cents=None))
        gap, retry, prices = (data[k] for k in ("recovered","replayed","prices"))
        self.assertEqual((gap["observations"],gap["deals"],gap["history_only"]), (6,9,["5","6","7"]))
        self.assertEqual((gap["booked"],gap["total"],gap["drawdown"]), (154,154,None))
        self.assertEqual((retry["applied"],retry["drawdown"]), (0,None))
        self.assertEqual(gap["history"],prices["history"])
        self.assertNotEqual(gap["head"],prices["head"])
        self.assertEqual((prices["total"], prices["drawdown"]), (154,516))
        self.assertEqual(prices["source_gaps"],gap["source_gaps"])
        self.assertEqual({tuple(row) for row in prices["source_gaps"]},
                         {(k,START+300,START+700) for k in ("live_ticks","live_deal_ref")})

    def test_each_interval_recovered(self):
        times = [r.ms for r in frames()][1:]
        for a,b in combinations(times,2):
            with self.subTest(a=a,b=b), TemporaryDirectory() as folder:
                data = exercise(Path(folder), (a,b))
                gap = data["recovered"]
                missing = sorted(p.ticket for p in LEDGER if START+a <= p.ms < START+b)
                self.assertEqual(gap["history_only"],missing)
                self.assertEqual(gap["observations"]+len(missing),9)
                self.assertIsNone(gap["drawdown"])
                self.assertEqual((gap["booked"],data["prices"]["drawdown"]), (154,516))

    def test_secondary_fills_do_not_repair_prices(self):
        with TemporaryDirectory() as folder:
            result = exercise(Path(folder),secondary=True)["recovered"]
        self.assertEqual(result["observations"],15)
        self.assertEqual(result["history_only"],[])
        self.assertEqual(result["booked"],154)
        self.assertIsNone(result["drawdown"])

    def test_gap_between_marks_without_deals(self):
        data = run(missing_quotes(frames(),(201,299)))
        self.assertIsNone(data["portfolio"]["drawdown"])
        self.assertEqual(window(data["timeline"],300,800)["portfolio"]["drawdown"],516)
        self.assertEqual(window(data["timeline"],0,800)["changes"][-1]["total"],154)
        self.assertEqual(window(data["timeline"],200,300)["missing_ms"],[201])

    def test_owner_preserved_and_no_fake_flat_state(self):
        data = run(missing_quotes(frames()))
        buy = next(c for c in data["cycles"] if c["owner"]=="Grid" and c["side"]=="BUY")
        self.assertEqual(buy["cross_actor"],["5"])
        self.assertEqual(buy["end"],580)
        self.assertEqual(buy["metrics"]["final_usd"],84)
        self.assertEqual(buy["metrics"]["quality"],"partial")
        self.assertIsNone(buy["metrics"]["loss_usd"])
        self.assertEqual(data["timeline"][6]["owners"]["Grid"]["positions"],1)
        self.assertIsNone(data["timeline"][6]["owners"]["Grid"]["total"])

    def test_missing_outside_outage_and_counter_evidence(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            with opened(root) as con, closing(Journal(root/"grid.db")) as journal:
                gap = missing_quotes(marks())
                deliver(con[0],packet("A","partial",marks()[:3]))
                with self.assertRaisesRegex(ValueError,"disagree"):
                    project(con,journal,"bad",gap,LEDGER,flat_start=True,outage=OUTAGE)
                deliver(con[0],packet("A","last",marks()[7:]))
                with self.assertRaisesRegex(ValueError,"disagree"):
                    project(con,journal,"bad",gap,LEDGER,flat_start=True)
                bad = packet("B","wrong",marks()[3:4])
                bad["events"][0]["payload"]["order"]="42"
                deliver(con[0],bad)
                with self.assertRaisesRegex(ValueError,"disagree"):
                    project(con,journal,"bad",gap,LEDGER,flat_start=True,outage=OUTAGE)
                self.assertEqual(journal.db.execute("SELECT COUNT(*) FROM snapshots").fetchone()[0],0)


if __name__=="__main__":
    unittest.main()
