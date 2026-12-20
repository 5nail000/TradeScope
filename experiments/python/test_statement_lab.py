"""Two synthetic USD statement days. Amounts in cents. No broker mappings inferred."""
from dataclasses import replace
from itertools import permutations
import unittest

from archive_lab import Archive, Controls, Read, Scope
from history_projection import Projection
from statement_lab import Entry, settle


DAY=86400000
ACCOUNT=Scope("lab","statement-A","deals","","utc_ms")
DEAL=Entry("D",0,10,"trade",profit=2000,commission=-100)
CANCEL=replace(DEAL,revision=1,profit=0,state="cancelled")
REFUND=Entry("R",0,DAY+1,"refund",profit=100,related="D")
HOLD=Entry("A",0,30,"accrual",commission=-200,cost="K")
PAY=Entry("C",0,DAY,"charge",commission=-200,cost="K")


class StatementTests(unittest.TestCase):
    def setUp(self):
        self.controls=Controls()
        self.archive=Archive(":memory:",self.controls)
        self.addCleanup(self.archive.close)
        self.projection=Projection(":memory:")
        self.addCleanup(self.projection.close)

    def verify(self,day,gen,rows):
        a,b=day*DAY,(day+1)*DAY
        self.controls.record(ACCOUNT,a,b,gen,"independent-register",rows)
        _,result=self.archive.verify(ACCOUNT,a,b,Read("first",rows),Read("repeat",rows[::-1]+rows))
        self.assertEqual(result,"verified_archive")

    def report(self,day=0,end=2):
        return self.projection.verified_report(self.archive,ACCOUNT,0,day*DAY,end*DAY)

    def test_two_statements_and_late_cancellation(self):
        self.verify(0,1,(DEAL,))
        self.verify(1,1,())
        old,original=self.report()
        self.assertEqual(original["cents"],1900)
        self.verify(0,1,(DEAL,DEAL))
        self.assertEqual(self.report(),(old,original))
        self.controls.record(ACCOUNT,0,DAY,2,"independent-register",(CANCEL,DEAL))
        _,blocked=self.report()
        self.assertEqual((blocked["cents"],blocked["gaps"]),(None,[[0,DAY]]))
        self.verify(1,2,(REFUND,))
        self.assertIsNone(self.report()[1]["cents"])
        self.verify(0,2,(CANCEL,DEAL))
        revised,result=self.report()
        self.assertEqual(result["rows"],[["D",1,-100],["R",0,100]])
        self.assertEqual(result["cents"],0)
        self.assertEqual(self.report(end=1)[1]["cents"],-100)
        self.assertEqual(self.report(day=1)[1]["cents"],100)
        self.assertNotEqual(old,revised)
        self.assertEqual(self.projection.saved(old),original)

    def test_cancellation_permutations_and_independent_fee(self):
        fee=Entry("F",0,DAY+2,"standalone",fee=-50)
        for rows in permutations((CANCEL,DEAL,REFUND,fee)):
            result=settle(rows+rows,0,2*DAY)
            self.assertEqual((result["booked_cents"],len(result["rows"])),(-50,3))

    def test_settlement_boundary_exactly_once(self):
        self.verify(0,1,(HOLD,))
        self.verify(1,1,(PAY,))
        first=self.report(end=1)[1]
        second=self.report(day=1)[1]
        full=self.report()[1]
        self.assertEqual((first["booked_cents"],first["accrual_close"],first["change_cents"]),(0,-200,-200))
        self.assertEqual((second["booked_cents"],second["accrual_open"],second["change_cents"]),(-200,-200,0))
        self.assertEqual((full["booked_cents"],full["change_cents"]),(-200,-200))
        self.assertEqual(first["change_cents"]+second["change_cents"],full["change_cents"])

    def test_authorized_revision_of_commission_and_accrual(self):
        correction=replace(PAY,revision=1,commission=-175)
        result=settle([correction,PAY,HOLD],0,2*DAY)
        self.assertIsNone(result["change_cents"])
        amended=replace(HOLD,revision=1,commission=-175)
        report=settle([correction,PAY,amended,HOLD],0,2*DAY)
        self.assertEqual(report["change_cents"],-175)
        self.assertEqual(report["rows"],[("C",1,-175)])

    def test_incomplete_or_conflicting_components(self):
        for rows in ((CANCEL,), (DEAL,replace(CANCEL,commission=None)),
                     (DEAL,replace(CANCEL,profit=2000)), (DEAL,replace(DEAL,profit=10)),
                     (DEAL,replace(REFUND,related="other")), (PAY,), (HOLD,replace(PAY,cost="")),
                     (HOLD,PAY,replace(PAY,ticket="C2")),
                     (HOLD,replace(PAY,kind="trade",cost="")),
                     (Entry("Z",0,0,"unclassified",profit=100),)):
            with self.subTest(rows=rows):
                report=settle(rows,0,2*DAY)
                self.assertTrue(report["issues"])
                self.assertIsNone(report["booked_cents"])
                self.assertIsNone(report["change_cents"])

    def test_verified_input_does_not_override_uncertain_money(self):
        self.verify(0,1,(DEAL,replace(CANCEL,commission=None)))
        _,r=self.report(end=1)
        self.assertEqual(r["quality"],"unresolved")
        self.assertIsNone(r["cents"])
        self.assertTrue(r["issues"])
        self.assertEqual(len(self.archive.saved(r["checks"][0])[-1]),2)

    def test_fee_fields_and_external_flow(self):
        row=replace(DEAL,swap=-50,fee=-25)
        cancelled=replace(CANCEL,swap=-50,fee=-25)
        self.assertEqual(settle([row,cancelled,Entry("B",0,20,"external",profit=5000)],0,DAY)
                         ["booked_cents"],-175)

    def test_trade_commission_can_replace_accrual(self):
        row=replace(PAY,kind="trade",profit=1000)
        self.assertEqual(settle([HOLD,row],0,2*DAY)["change_cents"],800)
