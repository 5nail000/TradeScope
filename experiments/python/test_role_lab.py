"""AUD-014. Minutes from synthetic midnight converted to milliseconds."""
from dataclasses import replace
from decimal import Decimal as D
import unittest

from deployment_lab import Deployment
from role_lab import Link, Membership, Posting, Slice

M = 60000
H = 60*M
POST = Posting("lab","cash","p","X",42,77,10*H-M,10*H+M,12*H,12*H,D(20),
               "ea","ea","manager")
LINKS = (Link("lab","X",42,"ea",0,15*H), Link("lab","X",77,"manager",0,15*H))
DEP = (Deployment("lab","ea","V1","A","host",0,10*H),
       Deployment("lab","ea","V2","B","host",10*H,15*H),
       Deployment("lab","manager","M","C","other",0,15*H))
MEMBER = (Membership("lab","ea","old",0,11*H), Membership("lab","ea","new",11*H,15*H),
          Membership("lab","ea","author",0,15*H), Membership("lab","manager","service",0,15*H))
BASE = Slice("jan", LINKS, DEP, MEMBER)


class Roles(unittest.TestCase):
    def run_report(self, source=BASE, rows=(POST,), groups=None, clock="entry"):
        return source.report("lab",rows,13*H,groups,clock)

    def test_four_roles(self):
        item = self.run_report()["lines"][0]
        self.assertEqual((item["placement"].version,item["execution"].version,
                          item["owner"],item["exit"].instance),("V1","V2","ea","manager"))
        self.assertEqual(item["path"]["exit"]["version"],"V2")
        self.assertFalse(item["path"]["mixed_version"])
        self.assertEqual(item["groups"],("author","old"))

    def test_group_clocks(self):
        p = replace(POST,posted=11*H-M)
        for clock,expected in (("entry",20),("posting",20),("report",0)):
            self.assertEqual(self.run_report(rows=[p],groups=["old"],clock=clock)["selected_cash"],expected)
        self.assertEqual(self.run_report(groups=["new"],clock="posting")["selected_cash"],20)
        self.assertEqual(self.run_report(groups=["service"])["selected_cash"],0)
        self.assertEqual(self.run_report(groups=[])["selected_cash"],0)

    def test_duplicates_and_distinct_equal_amounts(self):
        rows = [POST,POST,replace(POST,uid="fee")]
        r = self.run_report(rows=rows,groups=["old","author"])
        self.assertEqual((r["account_cash"],r["selected_cash"]),(40,40))
        self.assertEqual(r,self.run_report(rows=reversed(rows),groups=["author","old"]))

    def test_link_must_not_infer_ownership_on_its_own(self):
        p = replace(POST,owner=None)
        r = self.run_report(rows=[p],groups=["author"])
        self.assertEqual((r["unassigned_cash"],r["selected_cash"]),(20,0))
        self.assertEqual(r["lines"][0]["active_at_fill"][0].version,"V2")

    def test_overlap_with_and_without_proof(self):
        overlap = replace(BASE,links=LINKS+(replace(LINKS[0],instance="second"),))
        r = self.run_report(overlap,[replace(POST,owner=None)],["old"])
        self.assertEqual(r["lines"][0]["execution"].state,"ambiguous")
        self.assertEqual((r["account_cash"],r["unassigned_cash"],r["selected_cash"]),(20,20,0))
        self.assertEqual(self.run_report(overlap,groups=["old"])["selected_cash"],20)

    def test_v1_v2_v1(self):
        s = replace(BASE,deployments=DEP+(replace(DEP[0],start=11*H,end=15*H),))
        s = replace(s,deployments=(DEP[0],replace(DEP[1],end=11*H),*s.deployments[2:]))
        line = self.run_report(s,[replace(POST,entered=10*H-M)])["lines"][0]
        self.assertTrue(line["path"]["mixed_version"])
        self.assertTrue(line["path"]["mixed_config"])

    def test_frozen_correction(self):
        original = self.run_report(groups=["old"])
        amended = replace(BASE,revision="feb",memberships=(replace(MEMBER[0],end=10*H),
                          replace(MEMBER[1],start=10*H),*MEMBER[2:]),
                          deployments=(replace(DEP[0],end=11*H),replace(DEP[1],start=11*H),DEP[2]))
        new = self.run_report(amended,groups=["old"])
        self.assertEqual((new["revision"],new["lines"][0]["execution"].version,
                          new["selected_cash"],new["account_cash"]),("feb","V1",0,20))
        self.assertEqual(self.run_report(groups=["old"]),original)
        self.assertEqual(original["selected_cash"],20)

    def test_conflict_and_unknown_version(self):
        r = self.run_report(rows=[replace(POST,owner="other")])
        self.assertEqual(r["unassigned_cash"],20)
        s = replace(BASE,deployments=DEP+(replace(DEP[1],version="V3"),))
        item = self.run_report(s)["lines"][0]
        self.assertFalse(item["path"]["complete"])
        self.assertEqual((item["execution"].state,item["owner"]),("conflict","ea"))

    def test_wrong_inputs(self):
        for p in (replace(POST,account="other"),replace(POST,cash=D(7)),
                  replace(POST,uid="z",owner="other"),replace(POST,exited=14*H)):
            with self.assertRaises(ValueError):
                self.run_report(rows=[POST,p])
        with self.assertRaises(ValueError):
            self.run_report(clock="now")
