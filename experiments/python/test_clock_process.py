"""LAT-06. Offline process harness and negative controls. No host speed threshold."""
from dataclasses import FrozenInstanceError, replace
import unittest

from clock_pair_report import observation
from clock_process import freeze, run, score
from clock_process_report import plans, summarize


class ClockProcessTests(unittest.TestCase):
    def setUp(self):
        self.obs = {"A": observation("A"), "B": observation("B", 12000, shift=400000)}
        self.controls = {"A": (100000000, 100000000, 0), "B": (100000100, 100012000, -400000)}
        self.decision = freeze(self.obs["A"], self.obs["B"])

    def test_decision_is_fixed_before_opening_controls(self):
        with self.assertRaises(FrozenInstanceError):
            self.decision.order = "B_first"
        scored = score(self.decision, self.controls, self.obs)
        self.assertEqual(scored["exact_us"], 12000)
        self.assertEqual(scored["receipt_delta_us"], 100)
        self.assertEqual(scored["wait_b_us"], 11900)

    def test_incorrect_direction_and_missed_witness_rejected(self):
        for changed in (replace(self.decision, order="B_first"),
                        replace(self.decision, interval=(5, 6000)),
                        replace(self.decision, a=(0, 10))):
            with self.assertRaises(ValueError):
                score(changed, self.controls, self.obs)

    def test_wrong_unshifted_time_or_receipt_is_not_accepted(self):
        for bad in ((100000100, 100000100, 0), (100000001, 100000000, 0)):
            with self.assertRaises(ValueError):
                score(self.decision, dict(self.controls, A=bad), self.obs)

    def test_probe_timestamp_must_be_inside_exchange(self):
        a = self.obs["A"]
        bad = replace(a, probes=(replace(a.probes[0], server=a.probes[0].received+1),)+a.probes[1:])
        with self.assertRaisesRegex(ValueError, "outside exchange"):
            score(self.decision, self.controls, dict(self.obs, A=bad))

    def test_balanced_dispatch_and_predefined_negative_controls(self):
        sequence = list(plans())
        self.assertEqual(len(sequence), 77)
        for label in ("control", "delay_a", "delay_b", "second_b"):
            batch = [p for p in sequence if p[0] == label]
            self.assertEqual(sum(p[1] == "A" for p in batch)*2, len(batch))
        self.assertEqual([p[-1] for p in sequence[-3:]], ["missing", "restart", None])

    def test_live_pipe_pair_restart_and_clean_recovery(self):
        rows = run([("small", "B", 3000, 0, None), ("missing", "A", 0, 0, "missing"),
                    ("restart", "B", 0, 0, "restart"), ("new", "A", 0, 0, None)])
        self.assertEqual(rows[1]["reason"], "wrong_probe_count")
        self.assertEqual(rows[2]["reason"], "foreign_probe")
        for i in (0, 3):
            self.assertIn(rows[i]["order"], ("ambiguous", "A_first", "B_first"))
            self.assertEqual(rows[i]["exact_us"], rows[i]["receipt_delta_us"]+
                             rows[i]["wait_b_us"]-rows[i]["wait_a_us"])
        stats = summarize(rows)
        self.assertNotIn("exact_us", stats["missing"])
        self.assertEqual(stats["new"]["count"], 1)

    def test_invalid_plan_does_not_run_orphaned_observers(self):
        with self.assertRaisesRegex(ValueError, "Bad plan"):
            run([("bad", "A", 1, 1, None)])
