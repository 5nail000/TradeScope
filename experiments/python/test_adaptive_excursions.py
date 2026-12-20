"""ADAPT-01. Synthetic data only. No terminal connection."""
from decimal import Decimal as D
import unittest

try:
    import numpy as np
except ModuleNotFoundError as exc:
    raise unittest.SkipTest("ADAPT-01 requires NumPy in the project .venv") from exc

from adaptive_packed import Packed

from adaptive_excursions import Archive, Case, METHODS, Reader, chunks, width
from metric_boundaries import PriceMark, excursions


def fixture():
    # Outside spikes, same-ms quote pair, spread spike hidden by bar spread.
    rows = [(0, 60, 62), (500, 101, 103), (60000, 98, 100), (60000, 102, 120),
            (119999, 103, 105), (120001, 99, 101), (120002, 500, 502)]
    ticks = np.array(rows, dtype=[("time_msc", "i8"), ("bid", "f8"), ("ask", "f8")])
    dtype = [("time", "i8"), ("low", "f8"), ("high", "f8"), ("spread", "i4")]
    bars = {1: np.array([(0, 60, 101, 2), (60, 98, 103, 2), (120, 99, 500, 2)], dtype=dtype)}
    for n in (5, 15, 60):
        bars[n] = np.array([(0, 60, 500, 2)], dtype=dtype)
    return ticks, bars


class AdaptiveTests(unittest.TestCase):
    def test_partition(self):
        for start in (0, 1, 59999, 60000):
            for duration in (1, 60000, 60001, 125000, 3600000, 14400000, 86400000):
                stop = start+duration
                spans = list(chunks(start, stop, width(duration)))
                cursor = start
                for n, a, b in spans:
                    self.assertEqual(cursor, a)
                    self.assertLess(a, b)
                    if n:
                        self.assertEqual(a % (n*60000), 0)
                        self.assertEqual(b % (n*60000), 0)
                    cursor = b
                self.assertEqual(cursor, stop)

    def test_reference_and_spread(self):
        ticks, bars = fixture()
        archive = Archive(ticks, bars, 1.0)
        marks = [PriceMark(int(t), D(float(b)), D(float(a)), D(1)) for t, b, a in ticks[1:-1]]
        for sell in (False, True):
            ref = excursions(marks, "SELL" if sell else "BUY", D(101))["points"]
            expected = tuple(ref[k]["value"] for k in ("mae", "mfe"))
            for mode in METHODS:
                result = Reader(archive, mode).measure(Case(1, 120002, 101, sell))
                if sell and mode in ("native", "m1"):
                    self.assertEqual(result, (4, 1, True))
                    self.assertEqual(expected, (19, 1))
                else:
                    self.assertEqual(result, (*expected, False))

    def test_single_minute_and_empty(self):
        archive = Archive(*fixture(), 1.0)
        for mode in METHODS:
            r = Reader(archive, mode)
            self.assertEqual(r.measure(Case(60000, 60001, 101, True)), (19, 1, False))
            self.assertIsNone(r.measure(Case(60100, 60600, 101, False)))
            with self.assertRaises(ValueError):
                r.measure(Case(2, 200000, 101, False))

    def test_packed_all_thresholds(self):
        ticks, bars = fixture()
        archive = Archive(ticks, bars, 1.0)
        packed = Packed(archive)
        for sell in (True, False):
            for a,b in [(0, 120003), (1, 120002), (3000, 120000), (60000, 60001),
                        (60000, 120000), (60001, 61000), (1, 119999)]:
                case = Case(a, b, 101, sell)
                ref = Reader(archive, "full").measure(case)
                for threshold in (None, 0, 14400000):
                    self.assertEqual(packed.evaluate(case, threshold), ref[:2] if ref else None)

    def test_missing_minute_is_not_interpolated(self):
        ticks, bars = fixture()
        ticks = ticks[[0,1,-2,-1]]
        bars[1] = bars[1][[0,2]]
        archive = Archive(ticks, bars, 1.0)
        for mode in METHODS:
            self.assertIsNone(Reader(archive, mode).measure(Case(60000, 120000, 99, True)))
        self.assertIsNone(Packed(archive).evaluate(Case(60000, 120000, 99, True), 0))

    def test_bar_mismatch_rejected(self):
        ticks, bars = fixture()
        bars[1]["high"][1] += 1
        with self.assertRaises(ValueError):
            Archive(ticks, bars, 1.0)


if __name__ == "__main__":
    unittest.main()
