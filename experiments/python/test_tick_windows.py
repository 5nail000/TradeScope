from collections import Counter
from decimal import Decimal
from pathlib import Path
import tempfile
import unittest

from tick_windows import TickWindow, digest, fixture, points, replay, saved, synthetic


class WindowTests(unittest.TestCase):
    def test_exact_sell_and_negative_controls(self):
        for extra in (False, True):
            report = synthetic(extra)
            self.assertEqual(report["n"], 5 + extra)
            self.assertEqual(report["path_usd"], [-2, 300, -10] + [-10]*extra + [-50, 120])
            self.assertEqual(report["drawdown_usd"], 350)
            cases = report["cases"]
            self.assertEqual(cases["time_only"]["observed"], (10, 300))
            self.assertEqual(cases["set"]["same_hash"], not extra)
            self.assertEqual(cases["set"]["observed"], (50, 300))
            for name in ("overlap", "restart", "truncated"):
                item = cases[name]
                self.assertEqual(item["full"], (50, 300))
                self.assertEqual(item["after"], ["T3"]*(1 + extra) + ["T4"])
                self.assertTrue(item["same_hash"] and item["same_multiplicity"])
                self.assertEqual([r["accepted"] for r in item["history"][1:]], [5 + extra]*3)
                self.assertEqual([r["waiting"] for r in item["history"][1:]], [0]*3)
            gap = cases["unavailable"]
            self.assertIsNone(gap["full"])
            self.assertEqual(gap["observed"], (10, 300))
            self.assertEqual(gap["history"][-1],
                             dict(accepted=4+extra, committed=2, waiting=2+extra, through=7249))

    def test_late_group_releases_later_ticks(self):
        ref = fixture(True)
        state, _ = replay(ref, 7250, 1, recover=False)
        self.assertEqual(state.ticks(), ref[:3] + ref[-1:])
        self.assertEqual(state.ticks(committed=True), ref[:2])
        state = TickWindow.restore(state.checkpoint())
        state.push(7250, 7250, ref[2:5])
        self.assertEqual(state.ticks(committed=True), ref)
        self.assertEqual(state.confirmed, 10000)
        state.push(7250, 7250, ref[2:3], partial_ms=7250)
        self.assertEqual(state.ticks(committed=True), ref)

    def test_differing_complete_snapshots_never_silently_replace(self):
        ref = fixture(False)
        alternatives = [[], ref[2:3], ref[2:4][::-1], [*ref[2:4], ref[3]]]
        for group in alternatives:
            s = TickWindow(1)
            s.push(1, 10000, ref)
            s.push(7250, 7250, group)
            s = TickWindow.restore(s.checkpoint())
            self.assertEqual(s.confirmed, 7249)
            self.assertEqual(s.conflicts[7250], {tuple(ref[2:4]), tuple(group)})
            s.push(1, 10000, ref)
            self.assertEqual(s.confirmed, 7249)
        self.assertEqual(Counter(ref[2:4]), Counter(ref[2:4][::-1]))
        self.assertNotEqual(digest(ref[2:4]), digest(ref[2:4][::-1]))

    def test_entirely_missing_group_and_partial_prefix_mismatch(self):
        s = TickWindow(1)
        ref = fixture(False)
        s.push(1, 10000, ref[:2] + ref[-1:], partial_ms=7250)
        self.assertEqual(s.confirmed, 7249)
        s.push(7250, 7250, ref[3:4], partial_ms=7250)
        s.push(7250, 7250, ref[2:4])
        self.assertIn(7250, s.conflicts)

    def test_new_tick_inside_previously_empty_interval(self):
        s = TickWindow(1)
        s.push(1, 5, [])
        s.push(4, 6, [(4, "1", "2")])
        self.assertEqual(s.confirmed, 3)
        self.assertIn(4, s.conflicts)

    def test_bad_windows_do_not_change_checkpoint(self):
        ref = fixture(False)
        s = TickWindow(1)
        previous = s.checkpoint()
        for start, end, rows in [(2, 9, []), (1, 0, []), (1, 2, ref), (1, 10000, ref[::-1])]:
            with self.assertRaises(ValueError):
                s.push(start, end, rows)
            self.assertEqual(s.checkpoint(), previous)

    def test_buy_side_empty_and_crossed_quote(self):
        price, step = Decimal("100"), Decimal("0.01")
        self.assertEqual(points(fixture(False), True, price, step), (302, 0))
        self.assertIsNone(points([], False, price, step))
        with self.assertRaises(ValueError):
            points([(1, "100", "99")], True, price, step)

    def test_matching_archive_bounds_required(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            for i in (0, 1):
                (path / str(i)).write_text(
                    f"start\t1\t0\t0\t0\tEURUSD\tGBPUSD\t{i}\t9\nreference\ttrue\ttrue\n")
            (path / "load").touch()
            with self.assertRaisesRegex(ValueError, "ranges"):
                saved(path/"0", path/"load", path/"1")
