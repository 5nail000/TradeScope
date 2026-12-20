"""Verified synthetic pages expressed in UTC ms and USD cents."""
from dataclasses import replace
from pathlib import Path
import tempfile
import unittest

from history_projection import Posting, Projection

GOLD = ("gold",)
FAST = ("scalpers",)
BOTH = GOLD+FAST
D1 = Posting("D1",0,90,"trade",2000,"Q1","P1",BOTH)
D2 = Posting("D2",0,100,"trade",-800,"Q2","P2",GOLD,True)
D3 = Posting("D3",0,110,"trade",300,"Q3","P3",FAST,True)
D4 = Posting("D4",0,120,"trade",500,"Q4","P4",("trend",),True)
C1 = Posting("C1",0,130,"cash",20000)
D5 = replace(D1,ticket="D5",ms=240,cents=1200)
ALL = [D1,D2,D3,D4,C1,D5]


class ProjectionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)/"test.db"
        self.p = Projection(self.path)
        self.addCleanup(lambda: self.p.close())

    def page(self, rows, job="full", sequence=1, start=50, end=300, **kw):
        return self.p.import_page("A",job,sequence,start,end,rows,complete=True,**kw)

    def test_group_union_and_tick_boundary(self):
        self.page(ALL)
        values = [self.p.report("A",50,240,g)[1]["cents"] for g in (GOLD,FAST,BOTH,())]
        self.assertEqual(values,[1200,2300,1500,2000])
        self.assertEqual(self.p.report("A",240,300)[1]["cents"],1200)
        self.assertEqual(self.p.report("A",50,240,BOTH),self.p.report("A",50,240,FAST+GOLD))
        self.assertEqual(self.p.report("B",50,240)[1]["quality"],"partial")

    def test_resume_and_overlap(self):
        self.page(ALL[:3],"s",1,50,115)
        with self.assertRaises(InterruptedError):
            self.page(ALL[2:],"s",2,110,300,interrupt=True)
        self.p.close()
        self.p = Projection(self.path)
        self.assertEqual(self.p.checkpoint("A","s"),(1,115))
        self.assertIsNone(self.p.report("A",50,240)[1]["cents"])
        self.assertEqual(self.page(ALL[2:],"s",2,110,300),"applied")
        expected = self.p.report("A",50,240)
        self.assertEqual(self.page(reversed(ALL[2:]),"s",2,110,300),"duplicate")
        self.page(ALL)
        self.assertEqual(self.p.report("A",50,240),expected)

    def test_prior_opening(self):
        self.page(ALL)
        key,before = self.p.report("A",50,240)
        self.assertEqual(before["missing_open"],["P1"])
        prior = replace(D1,ticket="D0",ms=40,opening=True,cents=-100)
        self.page([prior],"context",1,0,50)
        _,after = self.p.report("A",50,240)
        self.assertEqual((after["missing_open"],after["cents"]),([],2000))
        self.assertEqual(self.p.saved(key),before)

    def test_partial_gap_repair_never_fixes_other_stream(self):
        self.page(ALL)
        for stream in ("ticks","deals"):
            self.p.add_gap("A",stream,70,160)
        self.page([D2,D3],"mid",1,100,120)
        _,r = self.p.report("A",50,240)
        self.assertEqual(r["gaps"],[["deals",70,100],["deals",120,160],["ticks",70,160]])
        self.assertEqual((r["observed_cents"],r["cents"]),(2000,None))
        self.page(ALL,"recover")
        _,r = self.p.report("A",50,240)
        self.assertEqual((r["cents"],r["gaps"]),(2000,[["ticks",70,160]]))

    def test_old_correction_and_frozen_slice(self):
        self.page(ALL)
        key,old = self.p.report("A",50,240,BOTH)
        self.page([replace(D1,revision=1,cents=1800)],"tail",1,240,300)
        self.page(ALL,"late")
        now = self.p.report("A",50,240,BOTH)[1]
        self.assertEqual((old["cents"],now["cents"]),(1500,1300))
        self.assertEqual(now["inputs"][0],["D1",1])
        self.assertEqual(self.p.saved(key),old)

    def test_conflict_retains_original_and_blocks_checkpoint(self):
        self.page(ALL)
        self.assertEqual(self.page([replace(D2,cents=-600)],"bad"),"conflict")
        self.assertEqual(self.p.checkpoint("A","bad"),(0,0))
        _,r = self.p.report("A",50,240)
        self.assertEqual((r["quality"],r["cents"],r["observed_cents"]),("conflict",None,None))
        self.page([replace(D2,revision=1,cents=-600)],"fix")
        self.assertEqual(self.p.report("A",50,240)[1]["cents"],2200)

    def test_empty_range_is_not_unread_range(self):
        self.assertIsNone(self.p.report("A",50,60)[1]["cents"])
        self.page([],"empty",1,50,60)
        self.assertEqual(self.p.report("A",50,60)[1]["cents"],0)

    def test_cancellation_and_account_adjustment(self):
        self.page(ALL)
        correction = Posting("C2",0,150,"adjustment",-75)
        self.page([replace(D1,state="cancelled",revision=1,cents=0),correction],"cancel")
        self.assertEqual(self.p.report("A",50,240)[1]["cents"],-75)
        self.assertEqual(self.p.report("A",50,240,BOTH)[1]["cents"],-500)

    def test_reject_incomplete_gaps_and_mutated_pages(self):
        with self.assertRaises(ValueError):
            self.p.import_page("A","full",1,50,300,ALL,complete=False)
        self.page([D1],"full",1,50,100)
        for args in [([D1,D2],"full",1,50,101),([D3],"full",2,101,120),
                     ([D2],"full",2,90,100),([replace(D2,revision=1)],"full",2,100,120)]:
            with self.assertRaises(ValueError):
                self.page(*args)
        self.assertEqual(self.p.checkpoint("A","full"),(1,100))


if __name__ == "__main__":
    unittest.main()
