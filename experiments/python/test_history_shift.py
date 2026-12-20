"""HISTORY-09. Compare the projected synthetic report to the independent LAT-01 controls."""
from copy import deepcopy
from dataclasses import replace
import unittest

from history_shift import compare, study
from latency_cases import blocks
from latency_lab import Cohort, detect


class HistoryShiftTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = study()
        cls.plan = [w["orders"] for w in cls.model["studies"]["shift"]["windows"]]
        cls.metadata = {ticket: Cohort() for block in cls.plan for ticket in block}

    def test_imported_results_reproduce_reference(self):
        for name in ("shift", "isolated", "partial"):
            series = self.model["studies"][name]
            self.assertEqual(series["ping_us"], 3200)
            for actual, expected in zip(series["windows"], detect(blocks(name)), strict=True):
                for key in ("n", "total", "complete", "p50", "p90", "p95", "p99",
                            "shift", "first_signal", "evidence", "delta"):
                    self.assertEqual(actual[key], expected[key], (name, key))
                for limit in ("at_least_500", "at_least_1000"):
                    for key in ("fraction", "denominator"):
                        self.assertEqual(actual[limit][key], expected[limit][key])
        isolated = self.model["studies"]["isolated"]["windows"]
        self.assertEqual([w["outliers"] for w in isolated], [[], ["1040"], [], []])
        partial = self.model["studies"]["partial"]["windows"][2]
        self.assertEqual(partial["excluded"][0]["fields"], ["method"])
        self.assertEqual(partial["excluded"][0]["ticket"], "2060")
        self.assertEqual(self.model["timing"]["2060"]["first_ms"], 980)

    def test_missing_context_cannot_match_by_magic(self):
        for w in self.model["studies"]["unknown"]["windows"]:
            self.assertEqual((w["n"], w["delta"], w["p50"], w["shift"]), (0, None, None, False))
            self.assertIsNone(w["at_least_1000"]["fraction"])
        for key in Cohort.__dataclass_fields__:
            for value in ("", "mismatch"):
                meta = {**self.metadata, "21": replace(Cohort(), **{key: value})}
                reports = compare(self.model, self.plan, meta, Cohort(), "101")["windows"]
                self.assertEqual(reports[1]["excluded"][0]["fields"], [key])
                self.assertEqual((reports[1]["n"], reports[1]["delta"]), (19, None))
                self.assertFalse(reports[2]["shift"])
                self.assertEqual(reports[2]["orders"][0], "41")
        incomplete = self.metadata.copy()
        del incomplete["21"]
        report = compare(self.model, self.plan, incomplete, Cohort(), "101")["windows"][1]
        self.assertEqual(report["excluded"][0]["fields"], ["context"])
        self.assertIsNone(report["delta"])

    def test_measurement_comes_from_projection_and_keeps_fixed_baseline(self):
        model = deepcopy(self.model)
        for ticket in self.plan[1]+self.plan[2]:
            model["timing"][ticket]["first_ms"] = 545
        def calculate():
            return compare(model, self.plan, self.metadata, Cohort(), "101")["windows"]
        self.assertEqual(calculate()[2]["delta"], 500)
        self.assertTrue(calculate()[2]["shift"])
        model["timing"]["20"]["quality"] = "missing_volume"
        self.assertTrue(all(w["delta"] is None and not w["shift"] for w in calculate()))

    def test_linked_operation_mismatches_and_bad_ordering(self):
        for field, value, reason in (("volume", "0.2", "lots"), ("side", "SELL", "side"),
                                     ("symbol", "OTHER", "symbol"), ("origin", 0, "owner")):
            model = deepcopy(self.model)
            model["timing"]["60"][field] = value
            last = compare(model, self.plan, self.metadata, Cohort(), "101")["windows"][-1]
            self.assertEqual(last["excluded"][0]["fields"], [reason])
            self.assertIsNone(last["delta"])
        with self.assertRaisesRegex(ValueError, "plan order"):
            compare(self.model, [self.plan[0]]*2, self.metadata, Cohort(), "101")
        with self.assertRaisesRegex(ValueError, "20 planned"):
            compare(self.model, [self.plan[0][1:]], self.metadata, Cohort(), "101")

    def test_no_implicit_authority_or_future_confirmation(self):
        with self.assertRaisesRegex(ValueError, "Synthetic study only"):
            compare(dict(self.model, synthetic=False), self.plan, self.metadata, Cohort(), "101")
        with self.assertRaisesRegex(ValueError, "target"):
            compare(self.model, self.plan, self.metadata, replace(Cohort(), version=""), "101")
        full = self.model["studies"]["shift"]["windows"]
        prefix = compare(self.model, self.plan[:2], self.metadata, Cohort(), "101")["windows"]
        self.assertEqual(full[:2], prefix)
        self.assertFalse(prefix[-1]["shift"])
        self.assertTrue(full[2]["shift"])
        self.assertEqual(full[2]["evidence"], [1, 2])
