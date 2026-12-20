"""ADAPT-02. Equal levels at both edges and tied quotes in one millisecond."""
from decimal import Decimal as D
from types import SimpleNamespace
import unittest

try:
    import numpy as np
except ModuleNotFoundError as exc:
    raise unittest.SkipTest("ADAPT-02 requires NumPy in the project .venv") from exc

from adaptive_excursions import Case
from adaptive_hits import first_hits, Hit, ZERO
from adaptive_packed import Packed
from metric_boundaries import PriceMark, excursions


def series():
    raw = [(0, 40, 50), (100, 91, 94), (60001, 98, 102),
           (60001, 91, 125), (60001, 110, 125), (61000, 110, 120),
           (120800, 91, 125), (124900, 110, 120), (180011, 91, 125),
           (180012, 110, 120), (180013, 300, 305)]
    ticks = np.array(raw, dtype=[("time_msc", "i8"), ("bid", "i4"), ("ask", "i4")])
    data = SimpleNamespace(times={0:ticks["time_msc"]}, data={0:ticks}, point=1.0)
    return Packed(data), raw


class HitTests(unittest.TestCase):
    def test_equal_edges_and_later_minutes(self):
        p, _ = series()
        for threshold in (None, 0):
            self.assertEqual(first_hits(p, Case(1,180013,100,False),threshold),
                             (Hit(9,91,100,0,0), Hit(10,110,60001,2,3)))
            self.assertEqual(first_hits(p, Case(1,180013,100,True),threshold),
                             (Hit(25,125,60001,1,2), Hit(6,94,100,0,0)))

    def test_no_invented_times(self):
        p, _ = series()
        self.assertEqual(first_hits(p, Case(60000,180000,120,False),0),
                         (Hit(29,91,60001,1,1), ZERO))
        self.assertIsNone(first_hits(p, Case(1000,60000,100,True),0))
        with self.assertRaises(ValueError):
            first_hits(p, Case(0,200000,100,True),0)

    def test_disagreeing_minute(self):
        p, _ = series()
        p.bounds[0][1][1] = 170
        with self.assertRaisesRegex(ValueError, "disagrees"):
            first_hits(p, Case(60000,180000,100,False),0)

    def test_against_decimal_reference_across_boundaries(self):
        p, raw = series()
        for a in (0, 1, 100, 101, 60000, 60001, 60002):
            for b in (61000, 120000, 180000, 180011, 180012, 180013, 180014):
                marks = [PriceMark(t,D(bid),D(ask),D(1)) for t,bid,ask in raw if a<=t<b]
                for sell in (False, True):
                    ref = excursions(marks,"SELL" if sell else "BUY",D(100))["points"]
                    got = first_hits(p,Case(a,b,100,sell),0)
                    if not marks:
                        self.assertIsNone(got)
                        continue
                    for name, hit in zip(("mae","mfe"),got):
                        r = ref[name]
                        self.assertEqual((hit.points,hit.price_points,hit.ms,hit.index),
                                         (r["value"],r["price"],r["ms"],r["index"]))
