"""LAT-05. Synthetic calibration and identity checks, independent of MT5."""
from dataclasses import replace
import unittest

from clock_pair import calibrate, compare
from clock_pair_report import cases, observation, replace_probe, report
from latency_lab import Probe, bounds


class ClockPairTests(unittest.TestCase):
    def setUp(self):
        self.a, self.b = cases()["narrow"]

    def test_reference_windows_shift_touch_reverse(self):
        rows = report()["outcomes"]
        self.assertEqual(rows["wide"]["order"], "ambiguous")
        self.assertEqual(rows["touch"]["order"], "ambiguous")
        self.assertEqual(rows["narrow"]["order"], "A_first")
        self.assertEqual(rows["shift"], rows["narrow"])
        self.assertEqual(rows["reverse"]["order"], "B_first")
        self.assertEqual(rows["drift"]["order"], "ambiguous")
        self.assertEqual(sum(r["order"] == "unavailable" for r in rows.values()), 11)

    def test_legacy_replay_cannot_fake_ten_round_trips(self):
        repeated = [Probe("A", 899, 900, 901)]*5 + [Probe("A", 1099, 1100, 1101)]*5
        self.assertIsNone(bounds(1000, "A", repeated, resolution_ms=1, drift_ppm=0))

    def test_identical_retries_are_idempotent(self):
        a, b = self.a, self.b
        result = compare(replace(a, probes=a.probes[::-1]*3), replace(b, probes=b.probes*2))
        self.assertEqual(result["repeats"], (20, 10))
        self.assertEqual(result["interval_us"], compare(a, b)["interval_us"])

    def test_duplicate_collision_and_missing_probe_are_distinct(self):
        for name, why in (("copies_only", "wrong_probe_count"), ("renamed_copy", "repeated_window"),
                          ("changed_copy", "conflicting_probe"), ("reset", "foreign_probe")):
            result = compare(*cases()[name])
            self.assertIsNone(result["interval_us"])
            self.assertEqual(result["reason"], why)

    def test_pairwise_inconsistency_even_if_event_intervals_overlap(self):
        obs = replace(observation("A", width=0, spacing=1000000, drift=1000), error_us=0)
        obs = replace_probe(obs, server=obs.probes[0].server+2000)
        legacy = [Probe("A", p.sent/1000, p.server/1000, p.received/1000) for p in obs.probes]
        self.assertIsNone(bounds(obs.entry/1000, "A", legacy, resolution_ms=0, drift_ppm=1000))
        self.assertEqual(compare(obs, self.b)["reason"], "incompatible_probes")

    def test_equal_event_is_required(self):
        for field in ("account", "symbol", "ticket", "kind", "revision"):
            bad = replace(self.b, event=replace(self.b.event, **{field: "different"}))
            self.assertEqual(compare(self.a, bad)["reason"], "different_event")
        history = replace(self.a.event, kind="history_read")
        self.assertEqual(compare(replace(self.a, event=history), replace(self.b, event=history))["order"],
                         "unavailable")

    def test_foreign_sessions_roles_clocks_or_blocks(self):
        for field in ("role", "agent", "session", "assignment", "block", "clock"):
            ep = replace(self.a.endpoint, **{field: "other"})
            self.assertEqual(compare(replace_probe(self.a, endpoint=ep), self.b)["reason"], "foreign_probe")
        self.assertEqual(compare(self.b, self.a)["reason"], "wrong_roles")
        for field in ("block", "clock"):
            ep = replace(self.b.endpoint, **{field: "other"})
            obs = replace(self.b, endpoint=ep, probes=tuple(replace(p, endpoint=ep) for p in self.b.probes))
            self.assertEqual(compare(self.a, obs)["reason"], "different_reference")

    def test_five_before_and_after_strictly_required(self):
        a = self.a
        for modified in (replace_probe(a, received=a.entry), replace_probe(a, 9, sent=a.entry),
                         replace(a, probes=a.probes[:-1])):
            self.assertEqual(compare(modified, self.b)["order"], "unavailable")

    def test_invalid_or_unknown_inputs(self):
        a = self.a
        for modified in (replace(a, drift_ppm=None), replace(a, error_us=True),
                         replace(a, entry=-1), replace_probe(a, key=""),
                         replace_probe(a, sent=a.entry), replace_probe(a, received=float("nan"))):
            self.assertEqual(compare(modified, self.b)["order"], "unavailable")

    def test_integer_bounds_round_outward_and_retain_microseconds(self):
        obs = replace(observation("A", width=0, spacing=111, drift=1), error_us=0)
        self.assertEqual(calibrate(obs)[0], (obs.entry-1, obs.entry+1))
        a = replace(observation("A", width=0), error_us=0)
        b = replace(observation("B", delta=1, width=0), error_us=0)
        self.assertEqual(compare(a, b)["interval_us"], (1, 1))
