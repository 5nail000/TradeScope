"""HISTORY-12. Isolated synthetic first-fill controls."""
from decimal import Decimal as D
import unittest

from history_prices import first_prices, lesson, summarize
from history_spreads import lesson as spreads


def order(initial, last, fill, side="BUY"):
    def quote(p):
        return dict(state="ok" if p is not None else "gap",
                    ask=p if side == "BUY" else "106", bid=p if side == "SELL" else "92")
    return dict(side=side, events=[quote(initial), dict(quote(last), event="09:00:00.001", price=fill)])


class PriceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = lesson()
        cls.cases = cls.model["spreadCases"]

    def test_history_and_latency_are_unchanged(self):
        old = spreads()
        for key in old.keys()-{"spreadCases"}:
            self.assertEqual(self.model[key], old[key])
        for key in old["spreadCases"]:
            self.assertEqual(self.cases[key]["quotes"], old["spreadCases"][key]["quotes"])

    def test_same_total_different_components(self):
        self.assertEqual([w["prices"] for w in self.cases["price"]["windows"]], [
            dict(n=20, movement="0", residual="0", total="0"),
            dict(n=20, movement="8", residual="2", total="10"),
            dict(n=20, movement="2", residual="8", total="10")])
        self.assertEqual(self.cases["wide"]["windows"][2]["prices"]["total"], "0")

    def test_signed_prices_and_first_fill_only(self):
        for side, last, fill in (("BUY", "100.05", "100.02"), ("SELL", "99.95", "99.98")):
            r = order("100", last, fill, side)
            r["events"].append(dict(event="09:00:00.002", price="150"))
            self.assertEqual(first_prices(r, side, D("0.01")),
                             dict(movement=D(5), residual=D(-3), total=D(2), ambiguous=False))

    def test_missing_and_partial_pairs(self):
        _, empty, partial = self.cases["gaps"]["windows"]
        self.assertEqual(empty["prices"], dict(n=0, movement=None, residual=None, total=None))
        self.assertEqual(partial["prices"]["n"], 18)
        self.assertEqual(partial["rows"]["41"]["prices"],
                         dict(movement=None, residual="0", total=None, ambiguous=False))
        self.assertEqual(partial["rows"]["42"]["prices"],
                         dict(movement=None, residual=None, total="0", ambiguous=False))

    def test_common_denominator_medians_do_not_add(self):
        window = dict(rows={k: {} for k in "abcde"})
        reports = {"a": order("100", "100", "104"), "b": order("100", "104", "104"),
                   "c": order("100", "100", "100"), "d": order(None, "100", "105"),
                   "e": order("100", None, "105")}
        summarize(window, reports, "BUY", D(1))
        self.assertEqual(window["prices"], dict(n=3, movement="0", residual="0", total="4"))

    def test_tied_fills_do_not_use_ticket_order(self):
        r = order("100", "101", "102")
        r["events"].append(dict(event="09:00:00.001", price="103"))
        self.assertEqual(first_prices(r, "BUY", D(1)),
                         dict(movement=None, residual=None, total=None, ambiguous=True))

    def test_reject_incompatible_inputs(self):
        for side, point in (("SELL", "1"), ("BUY", "0"), ("BUY", "NaN")):
            with self.assertRaises(ValueError):
                first_prices(order("100", "101", "102"), side, D(point))
