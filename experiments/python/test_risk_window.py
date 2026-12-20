from copy import deepcopy
from dataclasses import replace
from itertools import combinations
import unittest

from basket_cases import frames, run
from risk_window import window


class WindowTests(unittest.TestCase):
    def setUp(self):
        self.rows = run()["timeline"]
        items = frames()
        items[3] = replace(items[3], gaps=("Y",))
        self.gap = run(items)["timeline"]

    def test_partial_exit_on_boundary(self):
        span = window(self.rows, 300, 800)
        end = span["changes"][-1]
        self.assertEqual((end["booked"],end["floating_change"],end["total"]), (130,-376,-246))
        self.assertEqual(span["portfolio"]["contributions"], {"Grid":336, "Trend":180})
        self.assertEqual(span["portfolio"]["drawdown"], 516)
        self.assertEqual(window(self.rows, 200, 300)["changes"][-1]["booked"], 24)

    def test_existing_loss_does_not_count_again(self):
        after = window(self.rows, 700, 800)
        self.assertEqual(after["changes"][-1]["total"], 270)
        self.assertEqual(after["portfolio"]["drawdown"], 0)
        self.assertEqual(window(self.rows, 400, 700)["portfolio"]["drawdown"], 400)
        self.assertEqual(window(self.rows, 400, 700)["portfolio"]["peak_ms"], 580)

    def test_missing_first_or_last(self):
        for left, right in ((300,800), (100,300)):
            span = window(self.gap, left, right)
            self.assertIsNone(span["changes"][-1]["total"])
            self.assertIsNone(span["portfolio"]["drawdown"])
            self.assertEqual(span["changes"][-1]["booked"], 130 if left == 300 else 24)
            grid = window(self.gap, left, right, [{"Grid"}])
            self.assertEqual(grid, window(self.rows, left, right, [{"Grid"}]))

    def test_inside_gap_vs_outside(self):
        span = window(self.gap, 200, 800)
        self.assertEqual(span["changes"][-1]["total"], 154)
        self.assertEqual(span["missing_ms"], [300])
        self.assertIsNone(span["portfolio"]["drawdown"])
        self.assertEqual(window(self.gap, 400, 800), window(self.rows, 400, 800))

    def test_all_windows_and_unions(self):
        original = deepcopy(self.rows)
        for names in ({"Grid"}, {"Trend"}, {"Grid","Trend"}):
            levels = [sum(row["owners"][k]["total"] for k in names) for row in self.rows]
            for i,j in combinations(range(len(self.rows)), 2):
                start, end = self.rows[i]["ms"], self.rows[j]["ms"]
                span = window(self.rows, start, end, [names,names])
                expected = max([0] + [a-b for a,b in combinations(levels[i:j+1],2)])
                p = span["portfolio"]
                self.assertEqual(span["changes"][-1]["total"], levels[j]-levels[i])
                self.assertEqual(p["drawdown"], expected)
                self.assertEqual(sum((p["contributions"] or {}).values()), expected)
        self.assertEqual(self.rows, original)

    def test_invalid_or_incomplete_state(self):
        for a,b in ((1,700),(700,700),(800,700),(0,900)):
            with self.assertRaises(ValueError):
                window(self.rows, a, b)
        for groups in ([],[{"absent"}]):
            with self.assertRaises(ValueError):
                window(self.rows, 300, 800, groups)
        del self.rows[4]["owners"]["Grid"]
        with self.assertRaises(ValueError):
            window(self.rows, 400, 800)


if __name__ == "__main__":
    unittest.main()
