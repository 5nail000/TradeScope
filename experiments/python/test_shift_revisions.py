from dataclasses import replace
import unittest

from latency_lab import Cohort, Sample, detect
from shift_revisions import Publication, Reading, Signal, replay
from shift_revisions_report import plan, readings, scenarios


def run(sequence):
    return list(replay(plan(4), sequence))


def events(snapshots):
    return [(e.at, e.signal, e.action, e.first_at) for s in snapshots for e in s["changes"]]


class ShiftRevisionTests(unittest.TestCase):
    def setUp(self):
        self.series = scenarios()
        self.shift = Signal("shift", 2)
        self.initial = self.series["conflict"][:3]

    def test_conflict_requires_new_revision(self):
        states = run(self.series["conflict"])
        self.assertEqual([s["at"] for s in states], [10, 20, 30, 40, 50])
        self.assertEqual(events(states), [(30, self.shift, "published", 30),
                                          (40, self.shift, "withdrawn", 30),
                                          (50, self.shift, "reconfirmed", 30)])
        disputed = states[3]["reports"][1]
        self.assertEqual((disputed["n"], disputed["total"], disputed["delta"]), (19, 20, None))
        self.assertEqual(disputed["excluded"], [
            dict(account="LAB", ticket=21, reason="conflicting_observations")])
        self.assertEqual(states[3]["changes"][0].tickets, (21,))
        self.assertEqual(states[2]["revisions"][21], 1)
        self.assertEqual(states[-1]["revisions"][21], 2)

    def test_baseline_changes_all_dependent_windows(self):
        states = run(self.series["baseline"])
        self.assertEqual([r["delta"] for r in states[3]["reports"]], [0, 467.5, 467.5])
        self.assertEqual(states[3]["reports"][0]["p50"], 512.5)
        self.assertEqual(states[3]["changes"][0].cause, "shift_not_confirmed")
        self.assertEqual(states[4]["reports"][1]["delta"], 935)
        self.assertEqual(events(states), events(run(self.series["conflict"])))

    def test_missing_baseline_blocks_all_comparisons(self):
        states = run(self.initial + [Publication(40, 3, readings([2], None, 2))])
        self.assertTrue(all(r["delta"] is None for r in states[-1]["reports"]))
        self.assertEqual(states[-1]["changes"][0].cause, "incomplete_baseline")

    def test_no_backdating_or_repacking(self):
        states = run(self.series["late"])
        self.assertEqual(events(states), [(50, self.shift, "published", 50)])
        reports = states[3]["reports"]
        self.assertEqual(reports[2]["excluded"][0]["reason"], "not_received")
        self.assertEqual(reports[3]["tickets"], list(range(61, 81)))
        self.assertEqual(states[4]["reports"][2]["tickets"], list(range(41, 61)))

    def test_isolated_outlier_and_uncertainty(self):
        signal = Signal("outlier", 1, 40)
        seq = self.series["isolated"]
        self.assertEqual(events(run(seq)), [(20, signal, "published", 20),
                                            (30, signal, "withdrawn", 20)])
        uncertain = Reading(Sample(40, 1000, limits_ms=(999, 1001)), 2)
        end = run(seq[:2] + [Publication(30, 2, (uncertain,))])[-1]
        ratio = end["reports"][1]["at_least_1000"]
        self.assertEqual((ratio["denominator"], ratio["unknown"], end["signals"]), (19, [40], ()))

    def test_onset_moves_only_when_evidence_changes(self):
        states = run(self.series["onset"])
        other = Signal("shift", 3)
        self.assertEqual(events(states), [(30, self.shift, "published", 30),
                                          (50, self.shift, "withdrawn", 30),
                                          (50, other, "published", 50),
                                          (60, other, "withdrawn", 50),
                                          (60, self.shift, "reconfirmed", 30)])
        self.assertFalse(states[3]["changes"])
        self.assertEqual(states[-1]["changes"][0].cause, "earlier_onset")

    def test_atomic_revision_and_mixed_method(self):
        conflict = readings([21], 45)
        fix = readings([21], 980, 2)
        for batch in (conflict+fix, fix+conflict):
            states = run(self.initial + [Publication(40, 3, batch)])
            self.assertFalse(states[-1]["changes"])
            self.assertEqual(states[-1]["signals"], (self.shift,))
        other = Reading(Sample(21, 980, Cohort(method="roundtrip")), 2)
        state = run(self.initial + [Publication(40, 3, (other,))])[-1]
        self.assertEqual(state["reports"][1]["excluded"][0]["reason"], "cohort")
        self.assertFalse(state["signals"])

    def test_order_cannot_move_even_if_excluded(self):
        for invalid in (Sample(21, None), Sample(21, 980, Cohort(method="roundtrip"))):
            with self.assertRaises(ValueError):
                list(detect([[invalid], [Sample(21, 980)]]))
        other = Sample(21, 45, Cohort(account="other"))
        self.assertEqual(len(list(detect([[other], [Sample(21, 980)]]))), 2)
        with self.assertRaises(ValueError):
            list(replay(plan() + (plan()[1],), ()))
        with self.assertRaises(ValueError):
            list(replay(((1, 2),), ()))

    def test_replay_preserves_publication_history(self):
        for seq in self.series.values():
            expected = run(seq)
            self.assertEqual(run(seq+seq), expected)
            for i in range(len(seq)+1):
                prefix = run(seq[:i])
                self.assertEqual(prefix, expected[:len(prefix)])

    def test_reject_bad_publication(self):
        for bad in (Publication(9, 1, ()), Publication(10, 1, ()), Publication(20, 0, ()),
                    Publication(20, 5, ()), Publication(20, 1, readings([21], 980)),
                    Publication(20, 3, readings([81], 980)), Publication(20, 2, readings([1], 0, 0)),
                    Publication(20, 2, (Reading(Sample(1, 45, Cohort(account="other"))),))):
            with self.assertRaises(ValueError):
                run(self.initial[:1] + [bad])

    def test_duplicate_with_another_ping_has_no_weight(self):
        reading = replace(self.initial[-1].updates[0].sample, ping_us=9999)
        states = run(self.initial + [Publication(40, 3, (Reading(reading),))])
        self.assertEqual(len(states), 3)
        self.assertEqual(states[-1]["reports"][2]["n"], 20)
