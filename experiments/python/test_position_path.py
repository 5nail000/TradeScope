from decimal import Decimal as D
import unittest

from money_cases import path
from position_path import Mark, evaluate
from tick_windows import fixture


def reference():
    samples = [Mark(ms,D(0),v) for (ms,_,_),v in zip(fixture(False),path()["path"])]
    return [Mark(0,D(0),D(0)),*samples,Mark(10001,D(120),D(0))]


class PathTests(unittest.TestCase):
    def test_sell(self):
        r = evaluate(reference(),closed=True)
        self.assertEqual((r["loss_ms"],r["profit_ms"],r["flat_ms"]),(7749,2251,1))
        self.assertEqual(r["duration_ms"],10001)
        self.assertEqual(r["loss_fraction"],D(7749)/10001)
        self.assertEqual((r["longest_loss_ms"],r["first_recovery_ms"],r["recovered"]),(4999,4999,2))
        self.assertEqual((r["peak_to_close_ms"],r["low_to_close_ms"]),(5001,2751))
        self.assertEqual((r["loss_usd"],r["peak_usd"],r["drawdown_usd"]),(50,300,350))
        self.assertEqual((r["capture"],r["giveback_usd"]),(D(".4"),180))
        self.assertFalse(r["low_before_peak"])
        self.assertEqual((r["crossings"],r["below_peak_ms"]),(3,7750))

    def test_missing_tick(self):
        marks = reference()
        del marks[4]
        r = evaluate(marks,closed=True,complete=False)
        self.assertEqual((r["observed_low"],r["final_usd"],r["state"]),(-10,120,"win"))
        self.assertIsNone(r["capture"])
        self.assertIsNone(r["loss_ms"])
        self.assertIsNone(evaluate(reference(),closed=True,ordered=False)["drawdown_usd"])

    def test_partial_and_unknown_conversion(self):
        marks = [Mark(0,D(0),D(0)),Mark(2,D(24),D(30)),Mark(8,D(30),D(0))]
        r = evaluate(marks,closed=True)
        self.assertEqual((r["peak_usd"],r["giveback_usd"]),(54,24))
        self.assertEqual(r["capture"],D(30)/54)
        marks[1] = Mark(2,D(24),None)
        r = evaluate(marks,closed=True)
        self.assertIsNone(r["peak_usd"])
        self.assertEqual(r["final_usd"],30)

    def test_open_loss_and_no_positive_max(self):
        r = evaluate(reference()[:2],closed=False)
        self.assertEqual(r["state"],"open")
        self.assertIsNone(r["first_recovery_ms"])
        self.assertIsNone(r["capture"])
        loss = evaluate([Mark(0,D(0),D(-2)),Mark(5,D(-1),D(0))],closed=True)
        self.assertIsNone(loss["capture"])
        self.assertEqual((loss["longest_loss_ms"],loss["recovered"]),(5,0))

    def test_negative_capture_and_net_classification(self):
        r = evaluate([Mark(1,D(0),D(10)),Mark(2,D(-2),D(0))],closed=True)
        self.assertEqual((r["state"],r["capture"],r["giveback_usd"]),("loss",D("-.2"),12))

    def test_zero_and_same_time(self):
        r = evaluate([Mark(2,D(0),D(-1)), Mark(2,D(0),D(3)), Mark(2,D(0),D(0))],closed=True)
        self.assertTrue(r["low_before_peak"])
        self.assertIsNone(r["loss_fraction"])
        self.assertEqual((r["capture"],r["state"],r["loss_ms"]),(0,"flat",0))

    def test_longest_episode_boundaries_and_exact_zero(self):
        def episodes(points, **options):
            r = evaluate([Mark(ms,D(value),D(0)) for ms,value in points],closed=True,**options)
            return r["longest_loss_ms"], r["longest_start_index"], r["longest_end_index"]
        points = [(0,-1),(2,0),(3,-2),(5,-3),(8,0),(8,-1),(13,1)]
        self.assertEqual(episodes(points), (5,2,4))
        self.assertEqual(episodes(points[:-1]+[(15,-1)]), (7,5,None))
        self.assertEqual(episodes(points,complete=False), (None,None,None))
        self.assertEqual(episodes(points,ordered=False), (None,None,None))
        self.assertEqual(episodes([(0,0),(1,1)]), (0,None,None))
        self.assertEqual(episodes([(0,"-0.001"),(0,1)]), (0,0,1))

    def test_invalid_cutoff(self):
        with self.assertRaises(ValueError):
            evaluate(reference()[::-1],closed=True)
        with self.assertRaises(ValueError):
            evaluate(reference()[:-1],closed=True)


if __name__ == "__main__":
    unittest.main()
