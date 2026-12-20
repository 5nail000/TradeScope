"""Synthetic tests for MAE/MFE when a recovered timeline develops a conflict."""
from dataclasses import replace
from decimal import Decimal as D
import unittest

from tick_excursion_report import check_reference, synthetic, values
from tick_excursions import Position, evaluate, portfolio
from tick_windows import TickWindow

SELL = Position("p", "X", "SELL", D(100), D("0.01"), 0, 10)
BUY = replace(SELL, key="q", side="BUY")
ROWS = [(1, "99.99", "100.02", "0", "6", "0", "0"),
        (5, "97", "98", "0", "6", "0", "0"),
        (5, "99", "101", "0", "6", "0", "0"),
        (9, "100.5", "101", "0", "6", "0", "0")]


def state(rows=ROWS):
    s = TickWindow(0)
    s.push(0, 10, rows)
    return s


def metric(p, stream=None):
    return evaluate(p, "X", stream if stream is not None else state(), checked=True)


class MetricTests(unittest.TestCase):
    def test_sides_first_hit_and_same_ms_ordinal(self):
        for p, pair in ((SELL, ["100", "200"]), (BUY, ["300", "50"])):
            result = metric(p)
            self.assertEqual(values(result), pair)
            check_reference(p, ROWS, result)
        self.assertEqual(metric(SELL)["points"]["mae"],
                         dict(value=D(100), index=2, ordinal=1, ms=5, price=D(101)))
        self.assertEqual(metric(BUY)["price"]["mae"]["ordinal"], 0)

    def test_same_millisecond_orders_and_unknown_tie(self):
        inside = replace(SELL, opened=5, closed=5, open_after=1, close_after=2)
        result = metric(inside)
        self.assertEqual(values(result), ["100", "0"])
        self.assertEqual(result["points"]["mae"]["ordinal"], 1)
        self.assertIsNone(result["points"]["mfe"]["ms"])
        self.assertEqual(metric(replace(inside, open_after=2))["quality"], "missing")
        for p in (replace(SELL, opened=5), replace(SELL, closed=5),
                  replace(inside, close_after=3)):
            self.assertEqual(metric(p)["ambiguous_ms"], [5])
            self.assertIsNone(metric(p)["price"])

    def test_close_at_conflict_needs_proof_of_exclusion(self):
        s = state()
        s.push(5, 5, ROWS[1:2])
        before = replace(SELL, closed=5, close_after=0)
        self.assertEqual(metric(before, s), metric(before))
        for order in (None, 1, 2):
            r = metric(replace(before, close_after=order), s)
            self.assertEqual(r["quality"], "conflict")
            self.assertIsNone(r["points"])
        self.assertEqual(metric(replace(SELL, opened=6), s)["reason"], "beyond_frontier")

    def test_partial_group_preserves_known_observations(self):
        s = TickWindow(0)
        s.push(0, 10, ROWS[:2]+ROWS[3:], partial_ms=5)
        result = metric(BUY, s)
        self.assertEqual(result["quality"], "partial")
        self.assertEqual(values(result, "observed_points"), ["300", "50"])
        self.assertIsNone(result["price"])
        s.push(5, 5, ROWS[1:3])
        self.assertEqual(metric(BUY, s), metric(BUY))

    def test_no_ticks_no_point_and_pending_are_distinct(self):
        self.assertEqual(metric(SELL, state([]))["quality"], "missing")
        no_point = metric(replace(SELL, point=None))
        self.assertIsNotNone(no_point["price"])
        self.assertIsNone(no_point["points"])
        pending = evaluate(SELL, "X", state(), checked=False)
        self.assertIsNone(pending["points"])
        self.assertEqual(values(pending, "observed_points"), ["100", "200"])
        self.assertEqual(pending["reason"], "pending_reference")

    def test_premature_end_or_bad_quote_cannot_confirm_zero(self):
        incomplete = metric(replace(SELL, closed=11))
        self.assertEqual(incomplete["reason"], "outside_window")
        invalid = metric(SELL, state([(1, "2", "1", "0", "6", "0", "0")]))
        self.assertEqual(invalid["reason"], "invalid_quote")
        self.assertIsNone(invalid["price"])

    def test_equal_display_never_waives_exact_check(self):
        rows = [(1, "99.99", "100.1000000000001", "0", "6", "0", "0")]
        result = metric(SELL, state(rows))
        check_reference(SELL, rows, result)
        result["points"]["mae"]["value"] = D(10)
        with self.assertRaisesRegex(ValueError, "Exact extrema"):
            check_reference(SELL, rows, result)

    def test_bad_position_or_source_rejected(self):
        for change in (dict(side="invalid"), dict(opened=20), dict(open_after=-1),
                       dict(opened=5, closed=5, open_after=2, close_after=1)):
            with self.assertRaises(ValueError):
                replace(SELL, **change)
        with self.assertRaises(ValueError):
            evaluate(SELL, "Y", state(), checked=True)

    def test_benchmark_and_identical_copy_disclosure(self):
        result = synthetic()
        self.assertEqual(result["extreme"], dict(first=["10", "300"], reference=["50", "300"],
                                                 full=None, sizes=[1, 2]))
        self.assertEqual(result["copy"], dict(first=["50", "300"], reference=["50", "300"],
                                              full=None, sizes=[2, 3]))


class EligibilityTests(unittest.TestCase):
    def test_retract_only_crossing_positions_even_if_extrema_are_unchanged(self):
        s = state()
        other = replace(BUY, symbol="Y", key="y")
        early = replace(SELL, closed=4, key="e")
        cases = [BUY, SELL, early, other]
        streams = {"X":(s, True), "Y":(state(), True)}
        original = portfolio(cases, streams)
        self.assertEqual(len(original["eligible"]), 4)
        s.push(5, 5, [ROWS[1], ROWS[1], ROWS[2]])
        now = portfolio(cases, streams)
        self.assertEqual(now["eligible"], ["e", "y"])
        self.assertEqual(now["excluded"], {"disputed_ticks":2})
        for key in ("e", "y"):
            self.assertEqual(original["records"][key], now["records"][key])
        for key in ("p", "q"):
            self.assertIsNone(now["records"][key]["price"])
            self.assertIsNotNone(original["records"][key]["price"])
        s.push(5, 5, ROWS[1:3])
        streams["X"] = (TickWindow.restore(s.checkpoint()), True)
        self.assertEqual(portfolio(cases, streams), now)

    def test_missing_symbol_or_point_and_duplicate_keys(self):
        cases = [SELL, replace(BUY, point=None), replace(BUY, key="z", symbol="Z")]
        report = portfolio(cases, {"X":(state(), True)})
        self.assertEqual(report["total"], 3)
        self.assertEqual(report["eligible"], [SELL.key])
        self.assertEqual(report["excluded"], {"no_point":1, "unavailable_stream":1})
        with self.assertRaises(ValueError):
            portfolio([SELL, SELL], {})
