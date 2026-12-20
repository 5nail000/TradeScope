"""Segmented recovery. No database outside the temporary directory."""
from contextlib import closing
from dataclasses import replace
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from basket_cases import frames, run, trade
from basket_lab import Frame
from outage_cases import missing_quotes
from restart_cases import plan, revised
from segment_journal import SegmentJournal
from storage_cases import compare


class SegmentTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/"blocks.db"
        self.rows = frames()

    def save(self,*cuts):
        with closing(SegmentJournal(self.path)) as j:
            j.record(self.rows)
            for cut in cuts:
                result = j.resume(plan(self.rows[:cut]),save=True)
                self.assertEqual(result.report,run(self.rows[:cut]))

    def test_equivalent_and_smaller(self):
        stats = compare(120,10)
        whole, segmented = stats["whole"],stats["segmented"]
        self.assertEqual(whole["raw_bytes"],segmented["raw_bytes"])
        self.assertLess(segmented["combined_bytes"],whole["combined_bytes"])
        self.assertGreater(segmented["blocks_bytes"],0)

    def test_crash_leaves_no_dangling_block(self):
        self.save(3)
        worker = """
import os,sys
from segment_journal import SegmentJournal
from restart_cases import frames,plan
j = SegmentJournal(sys.argv[1])
j.resume(plan(frames()[:4]),save=True,before_commit=lambda:os._exit(47))
"""
        child = subprocess.run([sys.executable,"-c",worker,str(self.path)],cwd=Path(__file__).parent,
                               timeout=15,capture_output=True)
        self.assertEqual(child.returncode,47,child.stderr)
        with closing(SegmentJournal(self.path)) as j:
            for table in ("blocks","heads"):
                self.assertEqual(j.db.execute("SELECT COUNT(*) FROM "+table).fetchone()[0],1)
            resumed = j.resume(plan(self.rows))
            self.assertEqual((resumed.restored,resumed.report),(3,run()))

    def test_branches_share_prefix_only(self):
        self.save(3,4,9)
        fixed = revised(self.rows)
        with closing(SegmentJournal(self.path)) as j:
            j.record(fixed)
            new = j.resume(plan(fixed),save=True)
            self.assertEqual((new.restored,new.report),(3,run(fixed)))
            with j.db as db:
                db.execute("DELETE FROM frames")
        with closing(SegmentJournal(self.path)) as j:
            self.assertEqual(j.resume(plan(self.rows)).report,run())
            self.assertEqual(j.resume(plan(fixed)).report,run(fixed))

    def test_missing_ancestor_damaged_core_and_no_fabricated_past(self):
        self.save(1,3,4,9)
        plan_all = plan(self.rows)
        keys = plan_all.links()
        with closing(SegmentJournal(self.path)) as j:
            with j.db as db:
                db.execute("UPDATE heads SET core=? WHERE head=?",(b"damaged",keys[9]))
            self.assertEqual(j.resume(plan_all).restored,4)
            with j.db as db:
                db.execute("DELETE FROM blocks WHERE id=(SELECT block FROM heads WHERE head=?)",(keys[3],))
            recovered = j.resume(plan_all)
            self.assertEqual((recovered.restored,recovered.report),(1,run()))
            with j.db as db:
                db.execute("DELETE FROM frames")
            with self.assertRaisesRegex(ValueError,"Missing"):
                j.resume(plan_all)

    def test_gap_and_archived_close_then_new_cycle(self):
        self.rows = missing_quotes(self.rows)
        final = self.rows[-1]
        self.rows.append(Frame(900,final.quotes,(trade("10","new","BUY","1",100),)))
        self.save(3,5,8,9,10)
        with closing(SegmentJournal(self.path)) as j:
            report = j.resume(plan(self.rows)).report
            self.assertEqual(report,run(self.rows))
            self.assertEqual(report["cycles"][-1]["cycle"],2)
            self.assertIsNone(report["portfolio"]["drawdown"])

    def test_exact_history_when_leg_identifiers_do_not_sort_by_time(self):
        def rename(f):
            return replace(f,position={"B1":"z","B2":"a"}.get(f.position,f.position))
        self.rows = [replace(r,fills=tuple(map(rename,r.fills))) for r in self.rows]
        self.save(1,2,4,7,9)
        with closing(SegmentJournal(self.path)) as j:
            self.assertEqual(j.resume(plan(self.rows)).report,run(self.rows))


if __name__=="__main__":
    unittest.main()
