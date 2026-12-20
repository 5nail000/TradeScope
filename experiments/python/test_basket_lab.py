import unittest
from dataclasses import replace
from decimal import Decimal as D

from basket_cases import frames, run, trade, CONTRACTS
from basket_lab import Frame, Quote, replay, selected, virtual, compare_experts


class BasketTests(unittest.TestCase):
    def test_virtual_capital_is_explicit(self):
        rows = run()["timeline"]
        bare = virtual(rows,"Grid")
        self.assertIsNone(bare["curve"][-1]["return_fraction"])
        self.assertEqual(bare["curve"][3]["balance"],24)
        actual = virtual(rows,"Grid",D(1000))
        self.assertEqual(actual["curve"][3]["equity"],1320)
        self.assertEqual(actual["curve"][-1]["return_fraction"],D(".134"))
        self.assertEqual(actual["recovery"],D(134)/336)
        with self.assertRaises(ValueError):
            virtual(rows,"Grid",D(0))

    def test_only_matched_change_intervals(self):
        rows = run()["timeline"]
        comparison = compare_experts(rows,"Grid","Trend",100)
        self.assertEqual((comparison["used"],comparison["possible"]),(6,8))
        self.assertTrue(-1 <= comparison["correlation"] <= 1)
        self.assertIsNone(compare_experts(rows[:3],"Grid","Trend",100)["correlation"])
        rows[1]["owners"]["Grid"]["total"]=None
        self.assertEqual(compare_experts(rows,"Grid","Trend",100)["used"],4)

    def test_no_fake_diversification_when_flat(self):
        rows=run()["timeline"]
        for r in rows:
            r["owners"]["Trend"]["total"]=0
        self.assertIsNone(compare_experts(rows,"Grid","Trend",100)["correlation"])

    def test_components_and_direction(self):
        r = run()
        buy,sell,trend = r["cycles"]
        self.assertEqual((buy["magic"],sell["magic"]),(42,42))
        self.assertEqual([x["side"] for x in r["cycles"]],["BUY","SELL","BUY"])
        self.assertEqual((buy["peak_depth"],buy["peak_lots"]),(2,3))
        self.assertEqual(buy["additions"],[dict(ms=100,step=1,multiplier=2)])
        self.assertEqual(buy["cross_actor"],["5"])
        self.assertEqual(buy["path"][3]["lots"],D("2.6"))
        self.assertEqual(sell["path"][3]["lots"],1)
        self.assertNotIn("Manager",r["closed_stats"])
        self.assertEqual(buy["path"][3]["leg_floating"],dict(B1=36,B2=320))
        self.assertEqual((buy["path"][3]["booked"],buy["path"][3]["total"]),(24,380))
        self.assertEqual((buy["path"][5]["average"],buy["path"][5]["breakeven"]),(99,D("99.18")))
        self.assertEqual(buy["exit_span_ms"],80)
        self.assertEqual((buy["end"],sell["end"]),(580,800))
        self.assertEqual(buy["metrics"]["final_usd"],84)
        self.assertEqual(r["timeline"][-1]["total"],154)

    def test_grid_metric_oracles(self):
        r=run()
        buy=r["cycles"][0]
        self.assertEqual((buy["metrics"]["loss_usd"],buy["metrics"]["peak_usd"]),(400,380))
        self.assertEqual((buy["metrics"]["loss_ms"],buy["metrics"]["drawdown_usd"]),(280,416))
        self.assertEqual(buy["path"][3]["floating"],356)
        self.assertEqual(buy["max_floating_gain"],380)
        self.assertEqual(buy["risk_per_profit"],D(400)/84)
        self.assertEqual(r["closed_stats"]["Grid"]["expected"],67)
        self.assertIsNone(r["closed_stats"]["Grid"]["profit_factor"])

    def test_portfolio_uses_one_peak_and_trough(self):
        result=run()
        rows=result["timeline"]
        self.assertEqual([r["total"] for r in rows],[0,100,0,400,264,214,284,-116,154])
        r=result["portfolio"]
        self.assertEqual((r["drawdown"],r["peak_ms"],r["trough_ms"]),(516,300,700))
        self.assertEqual(r["contributions"],dict(Grid=336,Trend=180))
        self.assertEqual(sum(r["contributions"].values()),r["drawdown"])
        self.assertEqual(sum(e["equity_dd"] for e in r["experts"].values()),636)
        self.assertEqual(r["experts"]["Grid"]["balance_dd"],60)
        self.assertEqual(r["simultaneous_ms"],800)
        self.assertEqual((rows[1]["gross"]["X"],rows[1]["net"]["X"]),(4,2))
        self.assertEqual(selected(rows,[{"Grid"},{"Grid","Trend"}]),r)
        self.assertEqual(selected(rows,[{"Trend"}])["drawdown"],300)

    def test_offsetting_contribution_is_negative(self):
        rows=frames()[:5]
        result=run(rows)["portfolio"]
        self.assertEqual(result["contributions"],{"Grid":176,"Trend":-40})
        self.assertEqual(result["drawdown"],136)

    def test_gaps_preserve_known_components(self):
        f=frames()
        f[3]=replace(f[3],gaps=("Y",))
        result=run(f)
        self.assertIsNone(result["portfolio"]["drawdown"])
        self.assertEqual(result["portfolio"]["experts"]["Grid"]["equity_dd"],336)
        self.assertEqual(result["cycles"][2]["metrics"]["final_usd"],20)
        self.assertIsNone(result["timeline"][3]["total"])
        self.assertEqual(selected(result["timeline"],[{"Grid"}])["drawdown"],336)

    def test_stale_and_future_quotes(self):
        f=frames()[:2]
        f[1]=replace(f[1],quotes={"X":f[1].quotes["X"]})
        r=run(f,age=99)
        self.assertEqual(r["cycles"][2]["path"][1]["gap"],"stale")
        self.assertEqual(run(f)["timeline"][1]["total"],0)
        with self.assertRaises(ValueError):
            run([replace(f[0],quotes=f[1].quotes)])

    def test_new_cycle_only_after_zero_and_replay(self):
        f=frames()
        new=trade("10","B3","BUY","1",101)
        f[7]=replace(f[7],fills=(new,new))
        r=run(f)
        self.assertEqual(len(r["cycles"]),4)
        self.assertEqual(r["cycles"][-1]["cycle"],2)
        self.assertEqual(r["cycles"][-1]["peak_lots"],1)
        self.assertEqual(r["closed_stats"]["Grid"]["open"],1)
        self.assertEqual(r["timeline"][7]["gross"]["X"],2)

    def test_partial_entry_one_leg_and_charges(self):
        a=trade("a","B","BUY",".4",100,fee="-1")
        b=trade("b","B","BUY",".6","100.10",fee="-1")
        q=Quote(1,D("100.01"),D("100.03"))
        r=run([Frame(1,{"X":q},(a,b))])["cycles"][0]
        self.assertEqual((r["peak_depth"],r["charges"]),(1,-2))
        self.assertEqual(r["path"][0]["average"],D("100.06"))
        self.assertEqual(r["path"][0]["breakeven"],D("100.08"))
        self.assertEqual(r["path"][0]["total"],-7)

    def test_opposite_legs_use_distinct_spread_sides(self):
        f=frames()[0]
        q=Quote(0,D("99.98"),D("100.03"))
        r=run([replace(f,quotes={"X":q},fills=f.fills[:2])])
        self.assertEqual([c["path"][0]["floating"] for c in r["cycles"]],[-2,-3])
        self.assertEqual(r["timeline"][0]["net"]["X"],0)
        self.assertEqual(r["timeline"][0]["total"],-5)

    def test_manual_split_for_ambiguous_grid(self):
        a,b=frames()[:2]
        def split(items):
            return replay("LAB",items,CONTRACTS,max_age_ms=100,ambiguous={("Grid",42,"X","BUY")})
        with self.assertRaisesRegex(ValueError,"Unresolved"):
            split([a,b])
        result=split([replace(a,fills=(replace(a.fills[0],lane="first"),)),
                      replace(b,fills=(replace(b.fills[0],lane="second"),))])
        self.assertEqual([c["lane"] for c in result["cycles"]],["first","second"])

    def test_conflicting_or_unsafe_chain(self):
        first=frames()[0]
        first_buy=first.fills[0]
        for extra in [replace(first_buy,account="other"),replace(first_buy,lots=D(2)),
                      trade("a","B1","SELL",2,100,profit=1),trade("b","B1","BUY",1,100,profit=1)]:
            with self.assertRaises(ValueError):
                run([replace(first,fills=first.fills+(extra,))])
        for bad in [[replace(first,ordered=False)], [first,first], [frames()[-1]]]:
            with self.assertRaises(ValueError):
                run(bad)


if __name__ == "__main__":
    unittest.main()
