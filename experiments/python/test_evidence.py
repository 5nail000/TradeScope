import tempfile
from pathlib import Path
import unittest

from compare import journal, timings
from evidence import distribution, durations, excursions, observer_report


class OfflineTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "fixture"

    def test_partial_fill(self):
        self.assertEqual(durations(100, [(120, .2), (104, .1)], .3), (4, 20))
        self.assertEqual(durations(100, [(104, .1)], .3), (4, None))
        self.assertEqual(durations(100, [(99, .1)], .1), (None, None))
        self.assertEqual(durations(100, [(100, .1)], .1), (0, 0))

    def test_alert_boundaries(self):
        data = distribution([0, 499, 500, 999, 1000])
        self.assertEqual((data["ge500"], data["ge1000"], data["p50"]), (3, 1, 500))
        self.assertNotIn("ge500", distribution([2000], milliseconds=False))

    def test_quote_side(self):
        ticks = [(98, 101), (104, 106)]
        self.assertEqual(excursions(ticks, True, 100, 1), (2, 4))
        self.assertEqual(excursions(ticks, False, 103, 1), (3, 2))
        self.assertIsNone(excursions([], False, 103, 1))

    def test_missing_duplicate_changes_coverage_even_with_equal_extrema(self):
        rows = ["start\t1\t0\t0\t0\tX\tY\t1\t2"]
        for rate, n in [(0, 2), (250, 1), (1000, 2)]:
            rows += [f"tick\t0\t{rate}\t1\t100\t102"] * n
        self.path.write_text("\n".join(rows), encoding="utf-8")
        item = observer_report(self.path)["streams"][0]
        self.assertEqual(item["shared_ms"], 1)
        self.assertTrue(item["streams"]["250"]["same_excursions"])
        self.assertFalse(item["streams"]["250"]["same_multiplicity"])
        self.assertTrue(item["streams"]["1000"]["same_sequence"])

    def test_journal_scope_and_ambiguity(self):
        order = "x\t0\tt\tTrades\t'1': order #2 done in 90,01 ms"
        lines = [order, "x\t0\tt\tNetwork\t'1': authorized on MetaQuotes-Demo",
                 order, order.replace("order", "modify"), order.replace("'1'", "'3'"),
                 "x\t0\tt\tNetwork\tdisconnected", order]
        self.path.write_text("\n".join(lines), encoding="utf-16-le")
        times = journal(self.path)
        self.assertEqual(times, {("order", "2"): [90.01], ("modify", "2"): [90.01]})
        c = ["call", "0", "X", "1", "true", "100", "200"]
        control = [(c, ["reply", "0", "1", "90100"], ("order", "2"))]
        summary = timings(control, times)["async"]
        self.assertEqual(summary["call"]["p50"], .1)
        self.assertEqual(summary["reply"]["p50"], 90)
        self.assertEqual(summary["abs_reply_gap"]["p50"], .01)
        times["order", "2"].append(90.02)
        self.assertNotIn("journal", timings(control, times)["async"])
        self.assertNotIn("journal", timings(control * 2, {("order", "2"): [90]})["async"])

    def test_passive_agent(self):
        root = Path(__file__).parents[1] / "mql5"
        code = (root / "TradeScopeAgent.mq5").read_text()
        self.assertNotRegex(code, r"OrderSend|CTrade|#import|#include|WebRequest|SocketCreate")
        for replay in ("WarmReplay", "IndependentWarmReplay", "WarmIsolation"):
            self.assertIn('#include "TradeScopeAgent.mq5"', (root / (replay+".mq5")).read_text())
