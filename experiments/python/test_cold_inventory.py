"""An external inventory and verified interval are independent of any previous snapshot."""
from dataclasses import replace
from decimal import Decimal as D
from functools import partial
from itertools import combinations
import unittest

from basket_cases import frames, run
from cold_inventory import calculate as calculate_interval, inventory, POLICY
from grid_flow import LEDGER, START
from risk_window import window

calculate=partial(calculate_interval,ledger=LEDGER)


class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.rows=frames()
        self.start=inventory(300)
        self.stop=inventory(800)

    def test_all_boundaries_and_groups(self):
        full=run()["timeline"]
        for i,j in combinations(range(len(self.rows)),2):
            a,b=self.rows[i],self.rows[j]
            for groups in ([{"Grid"}],[{"Trend"}],[{"Grid","Trend"},{"Grid"}]):
                with self.subTest(start=a.ms,stop=b.ms,groups=groups):
                    result=calculate(POLICY,inventory(a.ms),a.quotes,self.rows[i+1:j+1],
                                     inventory(b.ms),complete=True,groups=groups)
                    period=window(full,a.ms,b.ms,groups)
                    for key in ("total","booked","floating_change"):
                        self.assertEqual(result[key],period["changes"][-1][key])
                    for key in ("drawdown","peak_ms","trough_ms","contributions"):
                        self.assertEqual(result[key],period["portfolio"][key])
                    self.assertIsNone(result["prior_cycle_start"])
                    self.assertIsNone(result["prior_cycle_mae"])

    def test_manager_does_not_take_position(self):
        result=calculate(POLICY,inventory(200),self.rows[2].quotes,self.rows[3:4],
                         inventory(300),complete=True,groups=[{"Grid"}])
        self.assertEqual((result["booked"],result["total"]),(24,520))

    def test_unknown_owner_allows_account_only(self):
        first,*rest=self.start.holdings
        anon=replace(self.start,holdings=(replace(first,owner=None),*rest))
        args=(POLICY,anon,self.rows[3].quotes,self.rows[4:],self.stop)
        result=calculate(*args,complete=True)
        self.assertEqual(result["unknown_positions"],["B1"])
        self.assertEqual((result["total"],result["drawdown"]),(-246,516))
        self.assertIsNone(result["contributions"])
        with self.assertRaisesRegex(ValueError,"membership"):
            calculate(*args,complete=True,groups=[{"Grid"}])

    def test_missing_opening_mark_and_independent_group(self):
        args=(POLICY,self.start,{"X":self.rows[3].quotes["X"]},self.rows[4:],self.stop)
        result=calculate(*args,complete=True)
        self.assertIsNone(result["total"])
        self.assertIsNone(result["drawdown"])
        self.assertEqual(result["booked"],130)
        self.assertEqual(calculate(*args,complete=True,groups=[{"Grid"}])["total"],-186)

    def test_mismatch_unconfirmed_and_wrong_account(self):
        first,*rest=self.start.holdings
        for start in (replace(self.start,complete=False),replace(self.start,account="other"),
                      replace(self.start,holdings=(first,first,*rest)),
                      replace(self.start,holdings=(replace(first,volume=D("0.7")),*rest))):
            with self.assertRaises(ValueError):
                calculate(POLICY,start,self.rows[3].quotes,self.rows[4:],self.stop,complete=True)
        with self.assertRaisesRegex(ValueError,"Unverified"):
            calculate(POLICY,self.start,self.rows[3].quotes,self.rows[4:],self.stop,complete=False)
        with self.assertRaisesRegex(ValueError,"ledger mismatch"):
            calculate(POLICY,self.start,self.rows[3].quotes,self.rows[3:],self.stop,complete=True)

    def test_contradictory_attribution_and_missing_exit(self):
        stop=inventory(400)
        first,*rest=stop.holdings
        wrong=replace(stop,holdings=(replace(first,owner="Manager"),*rest))
        with self.assertRaisesRegex(ValueError,"assignment"):
            calculate(POLICY,self.start,self.rows[3].quotes,self.rows[4:5],wrong,complete=True)
        with self.assertRaisesRegex(ValueError,"ledger mismatch"):
            calculate(POLICY,self.start,self.rows[3].quotes,[self.rows[4],*self.rows[6:]],self.stop,complete=True)

    def test_round_trip_missing_with_identical_boundary_holdings(self):
        # A previously unseen position opens and closes entirely between marks.
        pair=(replace(LEDGER[0],ticket="20",position="50",ms=START+320,cents=-100),
              replace(LEDGER[4],ticket="21",position="50",ms=START+380,cents=900))
        end=inventory(400)
        self.assertEqual(self.start.holdings,end.holdings)
        args=(POLICY,self.start,self.rows[3].quotes,self.rows[4:5],end)
        self.assertEqual(calculate(*args,complete=True)["booked"],0)
        with self.assertRaisesRegex(ValueError,"ledger mismatch"):
            calculate(*args,complete=True,ledger=LEDGER+pair)
        with self.assertRaisesRegex(ValueError,"Missing interval"):
            calculate(*args,complete=True,ledger=None)


if __name__=="__main__":
    unittest.main()
