from dataclasses import replace
from decimal import Decimal as D
import unittest

from deployment_lab import Trade, align
from match_window import freeze_matches


def trade(uid, ms):
    return Trade(uid,"X","BUY",ms,ms+1,D(1),D(100),D(101),D(0),D(0),D(1))


def window(real,test,actual=((-20,50),(-20,50)),segments=((-20,50,"A"),),tol=10):
    return freeze_matches(real,test,tol,actual=actual,requested=(-20,50),segments=segments)


class Window(unittest.TestCase):
    def setUp(self):
        self.r = [trade("R1",10),trade("R2",19)]
        self.t = [trade("T1",0),trade("T2",18)]

    def test_expanding_window_changes_optimum(self):
        early = align(self.r[:1],self.t,10)
        self.assertEqual(early["pairs"][0]["test"],"T2")
        guarded = window(self.r[:1],self.t,actual=((-20,19),(-20,19)))
        self.assertEqual(guarded["pairs"],[])
        self.assertIn("open_right",guarded["components"][0]["issues"])
        final = window(self.r,self.t)
        self.assertNotEqual(guarded["cut"],final["cut"])
        self.assertEqual([(p["real"],p["test"]) for p in final["pairs"]],[("R1","T1"),("R2","T2")])
        self.assertEqual(final,window(self.r[::-1],self.t[::-1]))

    def test_actual_start_matters(self):
        r = window(self.r,self.t,actual=((-9,50),(0,50)))
        self.assertTrue(r["shifted"])
        self.assertEqual(r["components"][0]["issues"],["open_left"])
        self.assertEqual(window(self.r,self.t,actual=((-10,50),(0,50)))["components"][0]["issues"],[])

    def test_propagation_through_chain(self):
        cuts = ((-20,15,"A"),(15,50,"B"))
        r = window(self.r,self.t,segments=cuts)
        self.assertEqual(len(r["components"]),1)
        self.assertEqual(r["components"][0]["issues"],["version_boundary"])
        self.assertFalse(r["pairs"])

    def test_spanning_and_unknown(self):
        r = window([trade("r",10)],[],segments=((-20,11,"A"),))
        self.assertEqual(r["components"][0]["issues"],["spanning_position"])
        self.assertEqual(window([],self.t[:1],segments=((1,40,"A"),))["components"][0]["issues"],
                         ["unknown_segment"])

    def test_oversize_component_does_not_consume_valid_component(self):
        rows = [trade(str(i),i) for i in range(11)] + [trade("clean",35)]
        r = window(rows,[trade("t",5),trade("other",35)])
        self.assertEqual(r["components"][0]["issues"],["over_limit"])
        self.assertEqual([x["real"] for x in r["pairs"]],["clean"])

    def test_no_force_on_ties(self):
        r = window(self.r[:1],[trade("x",9),trade("y",11)])
        self.assertEqual(r["pairs"],[])
        self.assertEqual(len(r["components"][0]["result"]["ambiguities"]),2)

    def test_incomplete_candidates_are_not_unmatched(self):
        r = window([trade("edge",-11)],[])
        self.assertIsNone(r["components"][0]["result"])
        r = window([trade("known",0)],[])
        self.assertEqual(r["components"][0]["result"]["unmatched_real"],["known"])

    def test_validation(self):
        for rows in ([trade("x",50)],self.r*2,[replace(self.r[0],lots=0)]):
            with self.assertRaises(ValueError):
                window(rows,self.t)
        with self.assertRaises(ValueError):
            window(self.r,self.t,segments=((0,11,"a"),(10,20,"b")))
