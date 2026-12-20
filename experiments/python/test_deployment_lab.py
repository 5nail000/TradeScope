from dataclasses import replace
from decimal import Decimal as D
import unittest

from deployment_lab import Deployment, Run, Trade, settings, changed_fields, attribution, compare_runs, align

A = Deployment("lab","grid","4.10","set-a","main",0,100)
B = replace(A,start=100,end=200,version="4.11")
C = replace(B,start=200,end=300,config="set-b")
R = Run("grid","4.10","set-a",0,100,"X","USD","lab-utc","verified-1","live")
T = replace(R,mode="single")
FILL = Trade("r","X","BUY",10,70,D(".1"),D(100),D(101),D(-2),D(-1),D(7))


class VersionTests(unittest.TestCase):
    def test_exact_exit_at_switch(self):
        r=attribution([A,B,C],"lab","grid",50,100)
        self.assertTrue(r["mixed_version"])
        self.assertFalse(r["mixed_config"])
        self.assertEqual(len(r["periods"]),1)
        self.assertEqual(r["exit"]["version"],"4.11")

    def test_switch_and_return_not_lost(self):
        last=replace(C,version=A.version,config=A.config)
        r=attribution([A,B,last],"lab","grid",50,250)
        self.assertEqual(r["entry"],r["exit"])
        self.assertTrue(r["mixed_version"])
        self.assertEqual([x["end"] for x in r["periods"]],[100,200,250])

    def test_settings_transfer_and_unknown(self):
        r=attribution([B,replace(C,trading_host="vps")],"lab","grid",125,210)
        self.assertTrue(r["transferred"])
        self.assertTrue(r["mixed_config"])
        self.assertFalse(r["mixed_version"])
        r=attribution([A,replace(B,effective=False)],"lab","grid",50,100)
        self.assertIsNone(r["mixed_version"])
        self.assertEqual(r["exit"]["state"],"unconfirmed")

    def test_gap_and_conflicting_assignments(self):
        for start,state in [(110,"unassigned"),(90,"conflict")]:
            r=attribution([A,replace(B,start=start)],"lab","grid",10,190)
            self.assertEqual(r["periods"][1]["state"],state)
            self.assertFalse(r["complete"])
        self.assertFalse(attribution([A],"other","grid",0,50)["complete"])

    def test_settings_identity_and_diff(self):
        spec=dict(lots="number",enabled="bool",label="text")
        raw=b";lab\nlots=0.10\nenabled=true\nlabel=private-lab"
        alt="label=private-lab\r\nenabled=TRUE\r\nlots=.1".replace("=.1","=0.1").encode("utf-16")
        x,y=settings(raw,spec),settings(alt,spec)
        self.assertNotEqual(x["raw"],y["raw"])
        self.assertEqual(x["normalized"],y["normalized"])
        self.assertNotIn("private-lab",str(x))
        self.assertEqual(changed_fields(raw,raw.replace(b"0.10",b"0.25"),spec),["lots"])
        for bad in [raw+b"\nlots=1",raw+b"\nextra=foo",raw.replace(b"true",b"true||0"),b""]:
            with self.assertRaises(ValueError):
                settings(bad,spec)


class ComparisonTests(unittest.TestCase):
    def test_modes_are_distinct(self):
        self.assertTrue(compare_runs([(R,T)],"exact")["exact_match"])
        new=replace(T,version="4.15")
        self.assertFalse(compare_runs([(R,new)],"exact")["eligible"])
        result=compare_runs([(R,new)],"retrospective")
        self.assertTrue(result["eligible"])
        self.assertFalse(result["exact_match"])

    def test_segment_gaps_and_unknown_metadata(self):
        later=replace(R,start=100,end=200,version="4.11")
        self.assertTrue(compare_runs([(R,T),(later,replace(later,mode="single"))],"segments")["eligible"])
        self.assertIn("discontinuous",compare_runs([(R,T),(R,T)],"segments")["issues"])
        for bad in (replace(T,config=None),replace(T,environment="other"),replace(T,mode="optimization"),
                    replace(T,symbol="Y"),replace(T,start=5),replace(T,clock="")):
            self.assertFalse(compare_runs([(R,bad)],"exact")["eligible"])

    def test_global_alignment_and_differences(self):
        rows=[FILL,replace(FILL,uid="r2",entered=12)]
        tests=[replace(FILL,uid="t1",entered=11),replace(FILL,uid="t2",entered=8,net=D(9))]
        r=align(rows,tests,2)
        self.assertEqual(r["matched"],2)
        self.assertEqual(r["pairs"][0]["test"],"t2")
        self.assertEqual(r["pairs"][0]["difference"]["net"],-2)

    def test_tied_match_is_not_assigned(self):
        tests=[replace(FILL,uid="a",net=D(-5)),replace(FILL,uid="b")]
        r=align([FILL],tests,1)
        self.assertEqual((r["matched"],r["possible_matches"]),(0,1))
        self.assertEqual(r["ambiguities"],[("r","a"),("r","b")])
        self.assertEqual(r["unmatched_real"],[])

    def test_unmatched_and_sequence(self):
        sell=replace(FILL,uid="s",side="SELL",entered=11)
        r=align([FILL,sell],[replace(FILL,entered=11),replace(sell,entered=10)],2)
        self.assertEqual(r["inversions"],1)
        r=align([FILL],[sell],2)
        self.assertEqual((r["unmatched_real"],r["unmatched_test"]),(["r"],["s"]))
        with self.assertRaises(ValueError):
            align([FILL]*11,[],1)


if __name__=="__main__":
    unittest.main()
