"""Synthetic comparisons only. No account data or terminal."""
from decimal import Decimal as D
import unittest

from execution_costs import METHOD
from history_shift import project_study, sample
from history_spreads import POINT, SOURCE, lesson, paired


def report(*widths):
    return dict(source=SOURCE, method=METHOD, symbol="EURUSD",
                events=[dict(state="gap", spread=None) if w is None else
                        dict(state="ok", spread=str(POINT*w)) for w in widths])


def compare(tickets, reports, point=POINT):
    return paired(dict(tickets=tickets, n=len(tickets)), reports,
                  point=point, source=SOURCE, symbol="EURUSD")


class SpreadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = lesson()
        cls.cases = cls.model["spreadCases"]

    def test_exact_history_and_fixed_windows(self):
        original = project_study(*sample(("shift",)))
        self.assertEqual(original, {key: self.model[key] for key in original})
        windows = original["studies"]["shift"]["windows"]
        self.assertEqual([w["p50"] for w in windows], [45, 980, 980])
        self.assertEqual(windows[-1]["delta"], 935)
        self.assertEqual(windows[-1]["evidence"], [1, 2])
        for case in self.cases.values():
            self.assertEqual(set(case["quotes"]), {str(i) for i in range(1, 61)})
            for actual, w in zip(case["windows"], windows, strict=True):
                self.assertEqual(set(actual["rows"]), set(w["tickets"]))
                self.assertEqual(actual["total"], 20)

    def test_contrasting_feeds(self):
        for name in ("wide", "stable"):
            for i, w in enumerate(self.cases[name]["windows"]):
                wide = name == "wide" and i > 0
                self.assertEqual((w["n"], w["setup"], w["first"], w["change"], w["wider"]),
                                 (20, "10", "30", "20", 20) if wide else (20, "10", "10", "0", 0))

    def test_empty_and_partial_coverage(self):
        _, empty, partial = self.cases["gaps"]["windows"]
        self.assertEqual(empty["n"], 0)
        self.assertTrue(all(empty[k] is None for k in ("setup", "first", "change", "wider")))
        self.assertEqual((partial["n"], partial["wider"], partial["change"]), (18, 18, "20"))
        self.assertEqual(partial["rows"]["41"], dict(setup=None, first="30", reasons=["stale", "ok"]))
        self.assertEqual(partial["rows"]["42"], dict(setup="10", first=None, reasons=["ok", "gap"]))

    def test_median_of_paired_changes_and_first_fill_only(self):
        w = compare("abc", {"a": report(0, 10, 90), "b": report(10, 20), "c": report(20, 0)})
        self.assertEqual((w["setup"], w["first"], w["change"], w["wider"]), ("10", "10", "10", 2))

    def test_no_unpaired_or_excluded_orders_in_either_median(self):
        w = compare("abcde", {"a": report(90, None), "b": report(None, 90), "c": report(1, 0),
                             "d": report(2, 0), "x": report(99, 99)})
        self.assertEqual((w["n"], w["total"], w["setup"], w["first"], w["change"], w["wider"]),
                         (2, 5, "1.5", "0", "-1.5", 0))
        self.assertEqual(w["rows"]["e"]["reasons"], ["missing", "missing"])
        self.assertNotIn("x", w["rows"])

    def test_incompatible_stream_or_plan(self):
        for key in ("source", "symbol", "method"):
            with self.assertRaises(ValueError):
                compare("a", {"a": {**report(1, 2), key: "different"}})
        for point in (D(0), D(-1), D("NaN"), D("Infinity")):
            with self.assertRaises(ValueError):
                compare("a", {}, point)
        with self.assertRaises(ValueError):
            compare("aa", {})
        with self.assertRaises(ValueError):
            paired(dict(tickets=[], n=1), {}, point=POINT, source=SOURCE, symbol="EURUSD")

    def test_guard(self):
        with self.assertRaises(ValueError):
            project_study({"synthetic": False}, {})
