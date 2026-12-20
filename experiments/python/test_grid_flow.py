"""Cross-layer checks with the fixed grid and independently supplied postings."""
from contextlib import ExitStack, closing
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from basket_restart import Journal
from flow_lab import START, STOP, opened
from grid_flow import AMENDED, LEDGER, deliver, marks, packet, project, revised, scenario


class GridFlowTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        root = Path(stack.enter_context(TemporaryDirectory()))
        self.connection = stack.enter_context(opened(root))
        self.journal = stack.enter_context(closing(Journal(root/"grid.db")))
        self.rows = marks()

    def send(self, rows, agent="A", tag="full"):
        deliver(self.connection[0],packet(agent,tag,rows))

    def apply(self, rows=None, ledger=LEDGER, job="base", *, complete=True, flat=True):
        return project(self.connection,self.journal,job,self.rows if rows is None else rows,
                       ledger,flat_start=flat,complete=complete)

    def test_recovery_with_two_agents_and_old_correction(self):
        data = scenario()
        prefix, run, amended, repeat = (data[key] for key in ("before","resumed","amended","repeated"))
        self.assertEqual((prefix["booked"],prefix["total"]), (24,400))
        self.assertEqual((run["observations"],run["deals"],run["total"],run["drawdown"]), (18,9,154,516))
        self.assertEqual((run["restored"],run["applied"]), (4,5))
        self.assertEqual((amended["restored"],amended["applied"],amended["booked"]), (3,6,151))
        self.assertEqual((repeat["restored"],repeat["applied"]), (9,0))
        for key in ("head", "history"):
            self.assertNotEqual(run[key],amended[key])
            self.assertEqual(amended[key],repeat[key])

    def test_incomplete_prefix_and_unknown_initial_state(self):
        self.send(self.rows)
        with self.assertRaisesRegex(ValueError,"Incomplete"):
            self.apply(complete=False)
        with self.assertRaisesRegex(ValueError,"Unknown initial"):
            self.apply(flat=None)
        self.assertEqual(self.journal.db.execute("SELECT COUNT(*) FROM snapshots").fetchone()[0],0)
        self.assertEqual(self.apply()["booked"],154)
        # A complete prefix must never mark its future as covered.
        report = self.connection[2].report("lab",START,STOP)[1]
        self.assertEqual(report["quality"],"partial")
        self.assertIsNone(report["cents"])

    def test_stale_replay_cannot_publish_new_amount(self):
        self.send(self.rows)
        self.apply()
        self.apply(revised(self.rows),AMENDED,"fix")
        with self.assertRaisesRegex(ValueError,"Stale"):
            self.apply()
        self.assertEqual(self.apply(revised(self.rows),AMENDED,"fix")["booked"],151)

    def test_independent_lot_and_time_checks(self):
        for i,(name,value) in enumerate((("lots","0.3"),("broker_ms",str(START+10)))):
            pkt = packet(str(i),"full",self.rows)
            pkt["events"][4]["payload"][name] = value
            deliver(self.connection[0],pkt)
            with self.assertRaisesRegex(ValueError,"Observation"):
                self.apply()
            # Remove just this test fixture so that the second mismatch is independent.
            with self.connection[0].db as db:
                db.execute("DELETE FROM observations WHERE agent=?", (str(i),))

    def test_correct_total_but_mismatched_individual_amounts(self):
        self.send(self.rows)
        changed = tuple(replace(p,cents=p.cents+({"5":1,"6":-1}.get(p.ticket,0))) for p in LEDGER)
        with self.assertRaisesRegex(ValueError,"Fill"):
            self.apply(ledger=changed)
        with self.assertRaisesRegex(ValueError,"disagree"):
            self.apply(ledger=LEDGER[:-1]+(replace(LEDGER[-1],order="99"),))

    def test_new_source_version_same_amount_invalidates_checkpoint(self):
        self.send(self.rows)
        old = self.apply()
        changed = tuple(replace(p,revision=1) if p.ticket=="5" else p for p in LEDGER)
        updated = self.apply(ledger=changed,job="revision")
        self.assertEqual(updated["restored"],0)
        self.assertEqual(updated["total"],old["total"])
        self.assertNotEqual(updated["head"],old["head"])

    def test_missing_quote_preserves_booked_cash(self):
        self.send(self.rows)
        self.rows[3] = replace(self.rows[3],gaps=("Y",))
        result = self.apply()
        self.assertEqual(result["booked"],154)
        self.assertIsNone(result["drawdown"])


if __name__=="__main__":
    unittest.main()
