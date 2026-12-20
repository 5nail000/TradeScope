"""TICKS-19. Deterministic missed-deadline checks and an isolated live timer."""
from itertools import pairwise
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

from tick_deferred_profile import hashes
from tick_fanout import prepare, run, trial
from tick_observer_lag import COMMON, ORDERS, PERIOD, delays, probe, stats


class ObserverLagTests(unittest.TestCase):
    def test_deadlines_anchored_to_origin(self):
        late, missed = delays([11, 42, 51, 60], 60, 10)
        self.assertEqual((late, missed), ([1, 22, 1, 0], 2))
        self.assertEqual(stats([(late, missed)])["slots"], 6)

    def test_late_wake_after_window_clips_only_missed_count(self):
        self.assertEqual(delays([10, 54], 32, 10), ([0, 34], 1))
        self.assertEqual(delays([10, 54, 60], 60, 10), ([0, 34, 0], 3))
        self.assertEqual(delays([30, 40], 30, 10), ([20], 2))

    def test_reject_incomplete_or_duplicate_wakes(self):
        for wakes, duration in (([], 10), ([9], 10), ([10, 10], 20), ([10], 20), ([10], 9)):
            with self.assertRaises(ValueError):
                delays(wakes, duration, 10)

    def test_pooled_nearest_rank_and_tail(self):
        values = stats([([i*1_000_000 for i in range(19)], 0), ([100_000_000], 3)])
        self.assertEqual(values["p95_ms"], 18)
        self.assertEqual(values["max_ms"], 100)
        self.assertEqual(values["above_5ms"], 15)
        self.assertEqual(values["slots"], 23)
        self.assertEqual(values["skipped"], 3)
        self.assertEqual(COMMON//PERIOD, 150)

    def test_balanced_sequence(self):
        for column in zip(*ORDERS):
            self.assertEqual(set(column), {0, 2, 4, 10})
        transitions = [pair for order in ORDERS for pair in pairwise(order)]
        self.assertEqual(len(set(transitions)), 12)

    @unittest.skipUnless(sys.platform == "win32" or sys.platform.startswith("linux"), "RSS sampler")
    def test_observer_stops_cleanly_with_and_without_recovery(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            templates = prepare(folder, 2)
            originals = [t[0] for t in templates]
            with probe() as pipe:
                control = run(originals, 0, observer=pipe, idle_ns=10*PERIOD)
            self.assertFalse(control["rows"])
            with probe() as pipe:
                loaded = trial(folder/"both", templates, 2, {}, observer=pipe)
            for timing in (control, loaded):
                trace = timing["observed"]
                values, skipped = delays(trace["wakes"], trace["duration_ns"])
                self.assertEqual(len(values)+skipped, trace["duration_ns"]//PERIOD)
            self.assertEqual([hashes(f) for f in originals], [t[3] for t in templates])
