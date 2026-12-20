import unittest
from dataclasses import replace

from latency_cases import blocks, calibration, clock_case, report, stop_cases
from latency_lab import Cohort, Quote, Sample, arrival_difference, bounds, detect, stop_delay, window


class CalibrationTests(unittest.TestCase):
    def test_intervals(self):
        self.assertEqual(clock_case(10), dict(interval=(-8,32), order="ambiguous"))
        self.assertEqual(clock_case(2), dict(interval=(8,16), order="A_first"))
        self.assertEqual(clock_case(2,400), clock_case(2))
        self.assertEqual(arrival_difference((8,16), (0,8))["order"], "ambiguous")

    def test_invalid_or_inadequate_probes(self):
        probes = calibration(1000, "A", 5)
        for group, drift in [(probes, None), (probes[1:], 0),
                             ([replace(probes[0], session="reset")]+probes[1:], 0),
                             ([replace(probes[0], server=9999)]+probes[1:], 0)]:
            self.assertIsNone(bounds(1000, "A", group, resolution_ms=1, drift_ppm=drift))
        interval = bounds(1000, "A", probes, resolution_ms=1, drift_ppm=100)
        self.assertLess(interval[0], 994)
        self.assertGreater(interval[1], 1006)


class StopTests(unittest.TestCase):
    def test_both_sides_and_touch(self):
        cases = stop_cases()
        for key in ("buy", "sell", "touch"):
            self.assertEqual(cases[key]["observed_ms"], 80)
            self.assertIsNone(cases[key]["broker_activation_ms"])
            self.assertEqual(cases[key]["jump"], key != "touch")

    def test_uncertain_crossing(self):
        cases = stop_cases()
        for key,state in [("changed","unknown_level"), ("gap","gap"), ("opposite","no_crossing"),
                          ("stop_limit","unsupported"), ("tied","ambiguous")]:
            self.assertEqual(cases[key]["state"], state)
            self.assertIsNone(cases[key]["observed_ms"])

    def test_first_eligible_tick(self):
        ticks = [Quote(1,97,99), Quote(2,98,100), Quote(3,102,104)]
        self.assertEqual(stop_delay("BUY_STOP", 100, 0, 5, ticks)["observed_ms"], 3)
        self.assertEqual(stop_delay("BUY_STOP", 100, 2, 5, ticks)["state"], "no_baseline")
        self.assertEqual(stop_delay("BUY_STOP", 100, 0, 5, ticks[::-1])["state"], "conflict")


class DetectionTests(unittest.TestCase):
    def test_shift_no_lookahead(self):
        results = detect(blocks("shift"))
        self.assertFalse(next(results)["shift"])
        first = next(results)
        self.assertEqual((first["delta"], first["shift"]), (935, False))
        second = next(results)
        self.assertTrue(second["first_signal"])
        self.assertEqual(second["evidence"], [1,2])
        for r in (first,second):
            self.assertEqual([r[p] for p in ("p50","p90","p95","p99")], [980]*4)
            self.assertEqual(r["at_least_500"]["fraction"], 1)
            self.assertEqual(r["at_least_1000"]["fraction"], 0)

    def test_isolated_and_partial(self):
        cases = report()["windows"]
        isolated = cases["isolated"][1]
        self.assertEqual((isolated["outliers"], isolated["at_least_1000"]["fraction"]), ([40], .05))
        self.assertEqual((isolated["p50"], isolated["p95"], isolated["p99"]), (45,45,1000))
        partial = cases["partial"][2]
        self.assertEqual((partial["n"], partial["total"], partial["delta"]), (19,20,None))
        self.assertEqual(partial["excluded"][0]["ticket"], 60)
        for case in ("steady", "isolated", "partial", "hidden"):
            self.assertFalse(any(r["shift"] for r in cases[case]))

    def test_blind_zone(self):
        r = report()
        self.assertEqual(r["windows"]["steady"], r["windows"]["hidden"])
        self.assertEqual([s["actual_ms"] for s in r["hidden_control"]], [55,1055,1055])
        self.assertTrue(all(s["inferred_roundtrip"] is None for s in r["hidden_control"]))

    def test_one_vote_per_order(self):
        base = next(blocks("steady"))
        self.assertEqual(window(base+[base[0]], Cohort())["n"], 20)
        conflict = window(base+[replace(base[0], ms=8)], Cohort())
        self.assertEqual(conflict["n"], 19)
        with self.assertRaises(ValueError):
            list(detect([base,base]))

    def test_empty_and_mismatched_strata(self):
        bad = [Sample(1, -1), Sample(2, None)]
        for i,k in enumerate(Cohort.__dataclass_fields__, 3):
            bad.append(Sample(i, 1000, replace(Cohort(), **{k:"other"})))
        r = window(bad, Cohort())
        self.assertEqual(r["n"], 0)
        self.assertIsNone(r["p50"])
        self.assertIsNone(r["at_least_1000"]["fraction"])


if __name__ == "__main__":
    unittest.main()
