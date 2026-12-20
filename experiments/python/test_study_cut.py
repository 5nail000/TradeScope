from dataclasses import replace
from fractions import Fraction
import unittest

from recovery_lab import Case
from study_cut import Plan, Revision, Roster, common_paths, rank_cut

PLAN = Plan("V1",300,10,11,40,9,10)
JAN = Roster("original",20,("a","b"))
A = Revision(Case("a","EA1","V1",((0,0,100),)),12,14,15,"a1")
B = Revision(Case("b","retired","V1",((0,0,900),)),12,16,19,"b1")
LATE = replace(B,known=35,case=replace(B.case,cohort="V2"),revision="b2")


class StudyCut(unittest.TestCase):
    def test_january_does_not_change_after_february(self):
        before = rank_cut(PLAN,JAN,[A,B],30)
        after = rank_cut(PLAN,JAN,[LATE,B,A,A],30)
        self.assertEqual(before,after)
        self.assertEqual((after["members"],after["percentile"]),(("a","b"),Fraction(1,2)))
        revised = rank_cut(PLAN,JAN,[LATE,A,B],30,retrospective=36)
        self.assertNotEqual(before["cut"],revised["cut"])
        self.assertEqual((revised["n"],revised["percentile"],revised["excluded"]),(1,1,{"b":"other_cohort"}))

    def test_retired_is_not_deleted(self):
        now = replace(JAN,ids=("a",),known=33)
        with self.assertRaises(ValueError):
            rank_cut(PLAN,now,[A,B],30)
        self.assertEqual(rank_cut(PLAN,JAN,[A,B],30)["n"],2)

    def test_observed_only_later(self):
        result = rank_cut(PLAN,JAN,[A,replace(B,known=31)],30)
        self.assertEqual(result["excluded"],{"b":"not_observed"})
        self.assertIsNone(result["revisions"]["b"])
        self.assertEqual(rank_cut(PLAN,JAN,[A,replace(B,known=30)],30)["n"],2)

    def test_open_gap_and_boundary(self):
        for c,why in ((replace(B,closed=None,case=replace(B.case,closed=False)),"open_at_cut"),
                      (replace(B,closed=30,known=30),"open_at_cut"),
                      (replace(B,case=replace(B.case,path=((0,0,None),))),"incomplete_path")):
            r = rank_cut(PLAN,JAN,[c],30)
            self.assertEqual(r["excluded"]["b"],why)
            self.assertIsNone(r["percentile"])
            self.assertEqual(r["population"],2)

    def test_no_tuning_on_holdout(self):
        for changes in (dict(locked=11),dict(training_until=12),dict(training_known=14),
                        dict(holdout_end=30),dict(threshold=-1)):
            with self.assertRaises(ValueError):
                rank_cut(replace(PLAN,**changes),JAN,[A,B],30)
        self.assertNotEqual(rank_cut(PLAN,JAN,[A,B],30)["cut"],
                            rank_cut(replace(PLAN,threshold=301),JAN,[A,B],30)["cut"])

    def test_conflicts(self):
        for rows in ([A,replace(A,revision="x")],[replace(A,known=13)]):
            with self.assertRaises(ValueError):
                rank_cut(PLAN,JAN,rows,30)

    def test_common_path_bias_visible(self):
        r = common_paths(JAN.ids,{"base":{"a":1,"b":-900},"other":{"a":0}})
        self.assertEqual((r["total"],r["common"],r["missing"]["other"]),(2,("a",),("b",)))
        self.assertTrue(r["conditional"])
        self.assertEqual(r["totals"],{"base":1,"other":0})
        self.assertIsNone(common_paths(JAN.ids,{"none":{}})["totals"]["none"])
        with self.assertRaises(ValueError):
            common_paths(JAN.ids,{"extra":{"c":3}})
