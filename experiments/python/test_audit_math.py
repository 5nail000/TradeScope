"""Synthetic audit regressions. Decimal USD, ordered frames, milliseconds."""
from dataclasses import replace
from decimal import Decimal as D
import unittest

from basket_cases import trade, run, frames
from basket_lab import Frame, Quote, ReplayState, advance, selected
from basket_restart import restore, state_bytes
from evidence import excursions as legacy
from metric_boundaries import AccountMark, PriceMark, account_drawdowns, excursions
from recovery_lab import Case, classify
from risk_window import window, virtual_period


def quote(t, bid=99, ask=100):
    return {"X":Quote(t,D(bid),D(ask))}


OPEN = trade("1","P","BUY","1",100,fee="-1")
CLOSE = trade("2","P","SELL","1",100,profit=0)


class MetricTests(unittest.TestCase):
    def test_external_flow_is_not_trading_loss(self):
        marks=[AccountMark(0,D(1000),D(1000)),AccountMark(10,D(600),D(600),D(-400)),
               AccountMark(20,D(600),D(570)),AccountMark(30,D(650),D(650))]
        d=account_drawdowns(marks,max_age_ms=10,covered=True)
        self.assertEqual(d["confirmed"],dict(balance=400,equity=430,adjusted_balance=0,adjusted_equity=30))
        del marks[2]
        d=account_drawdowns(marks,max_age_ms=10,covered=True)
        self.assertEqual(d["observed"]["adjusted_equity"],0)
        self.assertIsNone(d["confirmed"])
        self.assertIsNone(account_drawdowns(marks,max_age_ms=20,covered=False)["confirmed"])

    def test_units_and_extremum_times_both_sides(self):
        for side,prices,stop in (("BUY",("99","99.5"),98),("SELL",("101","100.5"),102)):
            marks = [PriceMark(t,D(p) if side=="BUY" else D(99),D(p) if side=="SELL" else D(101),unit)
                     for t,(p,unit) in enumerate(zip(prices,[D(".1"),D(".01")]))]
            r=excursions(marks,side,D(100),stop=D(stop))
            self.assertEqual((r["price"]["mae"]["value"],r["price"]["mae"]["ms"]),(1,0))
            self.assertEqual((r["points"]["mae"]["value"],r["points"]["mae"]["ms"]),(50,1))
            self.assertEqual(r["stop_fraction"],D(".5"))
            self.assertIsNone(excursions(marks,side,D(100),ordered=False)["price"])
            self.assertIsNone(excursions(marks,side,D(100),covered=False)["price"])
            marks[1]=replace(marks[1],point=None)
            r=excursions(marks,side,D(100))
            self.assertIsNotNone(r["price"])
            self.assertIsNone(r["points"])

    def test_empty_book_preserves_flags(self):
        r=excursions([PriceMark(5,D(0),D(0),D(".1"),6)],"BUY",D(100))
        self.assertEqual(r["gaps"],[(0,5,6,"no_quote")])
        self.assertIsNone(r["price"])
        self.assertIsNone(legacy([(0,0)],True,100,1))
        cycle=run([Frame(0,quote(0),(OPEN,)),Frame(5,quote(5,0,0))])["cycles"][0]
        self.assertEqual(cycle["path"][-1]["gap"],"empty_book")
        self.assertIsNone(cycle["metrics"]["loss_usd"])

    def test_instant_round_trip(self):
        r=run([Frame(0,quote(0)), Frame(1,quote(1),(OPEN,CLOSE))])
        m=r["cycles"][0]["metrics"]
        self.assertEqual((m["loss_usd"],m["final_usd"],m["loss_ms"]),(101,-1,0))
        self.assertEqual(r["portfolio"]["drawdown"],101)
        self.assertEqual(selected(r["timeline"],[{"Grid"}])["drawdown"],101)
        self.assertEqual(window(r["timeline"],0,1)["portfolio"]["drawdown"],101)

    def test_missing_quote_at_round_trip(self):
        r=run([Frame(1,{},(OPEN,CLOSE))])
        m=r["cycles"][0]["metrics"]
        self.assertEqual((m["quality"],m["loss_usd"],m["final_usd"]),("partial",None,-1))
        self.assertIsNone(r["portfolio"]["drawdown"])

    def test_explicit_gap_at_exit(self):
        r=run([Frame(0,quote(0),(OPEN,)),Frame(100,{},(CLOSE,),("X",))])
        self.assertEqual(r["cycles"][0]["metrics"]["quality"],"partial")
        self.assertEqual(r["timeline"][-1]["total"],-1)
        self.assertIsNone(r["portfolio"]["drawdown"])

    def test_gap_between_fresh_endpoints(self):
        r=run([Frame(0,quote(0),(OPEN,)),Frame(1000,quote(1000,101,101))],age=30)
        self.assertIsNone(r["cycles"][0]["metrics"]["loss_usd"])
        self.assertIsNone(r["portfolio"]["drawdown"])
        self.assertEqual(r["timeline"][-1]["total"],99)
        self.assertIsNone(run(frames(),age=100)["portfolio"]["drawdown"])
        self.assertEqual(run(frames(),age=120)["portfolio"]["drawdown"],516)

    def test_old_quote_after_gap_and_restart(self):
        state=ReplayState()
        advance(state,"LAB",[Frame(0,quote(0),(OPEN,)),Frame(10,{},gaps=("X",))],
                {"X":D(100)},max_age_ms=30)
        state=restore(state_bytes(state))
        advance(state,"LAB",[Frame(20,quote(0)),Frame(25,quote(25))],{"X":D(100)},max_age_ms=30)
        self.assertEqual([x["total"] for x in state.timeline],[-101,None,None,-101])

    def test_opening_balance_and_equity(self):
        def row(ms,booked,floating):
            return dict(ms=ms,owners={"A":dict(booked=D(booked),floating=D(floating),positions=1)})
        r=virtual_period([row(0,80,-100),row(1,95,-30)],"A",0,1,D(1000))
        self.assertEqual((r["opening_equity"],r["equity"],r["balance"],r["pnl"]),(900,985,1015,85))
        self.assertEqual((r["on_balance"],r["on_equity"]),(D(".085"),D(85)/900))

    def test_goal_specific_gap_and_settlement(self):
        c=Case("x","cluster","group",((0,-20,10),(10,None,None),(20,50,0)))
        self.assertEqual(classify(c,10,20,"profit")[0].outcome,"event")
        self.assertEqual(classify(c,10,20,"recovery")[0].outcome,"censored")
        self.assertEqual(classify(c,10,20,"deeper")[0].outcome,"censored")
        self.assertEqual(classify(replace(c,settlement_confirmed=False),10,20,"profit")[0].outcome,"censored")
        price=replace(c,path=((0,-20,10),(10,None,21)))
        self.assertEqual(classify(price,10,20,"deeper")[0].outcome,"event")

    def test_confirmed_close_and_horizon(self):
        from recovery_cases import controls
        from fractions import Fraction
        study=controls()
        self.assertEqual(study["profit"]["summary"]["event"],Fraction(1,5))
        self.assertEqual(study["recovery"]["summary"]["event"],Fraction(1,2))
        c=Case("x","cluster","group",((0,-100,300),(1,None,None),(2,100,0)))
        self.assertEqual(classify(c,300,500,"profit")[0].elapsed,2)
        self.assertEqual(classify(replace(c,closed=False),300,500,"profit")[0].outcome,"censored")
        self.assertEqual(classify(replace(c,settlement_confirmed=False),300,500,"profit")[0].outcome,"censored")

    def test_nonnegative_entry_is_not_a_recovery(self):
        for entry in (0,100):
            c=Case("x","cluster","group",((0,entry,300),(2,100,0)))
            self.assertEqual(classify(c,300,500,"recovery"),(None,"not_in_loss"))
            self.assertEqual(classify(c,300,500,"profit")[0].outcome,"event")
