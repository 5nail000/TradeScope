import unittest
from pathlib import Path

from load_report import cpu_stats, role_stats, tick_comparison


class LoadChecks(unittest.TestCase):
    def test_cpu_uses_process_time_and_all_cores(self):
        points = [(0, 8, 1000, 1048576, 1024), (300000, 8, 25000, 2048, 524288)]
        self.assertEqual(cpu_stats(points)["cpu_percent"], 1)
        self.assertEqual(cpu_stats(points)["working_mib"], 1)
        with self.assertRaises(ValueError):
            cpu_stats([points[0], (1000, 8, 2000, 2048, 2048)])

    def test_timer_delay_is_not_handler_cost(self):
        samples = [(0, 20, 0, 10, 0, 0, 1, 1, 0),
                   (0, 90, 70000, 12, 0, 0, 1, 1, 0),
                   (0, 299920, 225000, 8, 0, 0, 1, 0, 0)]
        result = role_stats(samples, 0, 0)
        self.assertEqual(result["double_period"], 1)
        self.assertEqual(result["work_us"]["p100"], 12)
        self.assertEqual(result["late_us"]["p100"], 125000)
        self.assertEqual(result["offline"], 1)
        with self.assertRaises(ValueError):
            role_stats(samples[:-1], 0, 0)

    def test_every_occurrence_counts(self):
        q = ["1", "1.1", "1.2", "0", "2", "0", "0"]
        alternate = [*q[:4], "130", *q[5:]]
        ref = {0: [q, q], 1: [q]}
        data = {(2, 0): [alternate], (2, 1): [q]}
        result = tick_comparison(ref, data, 2)
        self.assertFalse(result["0"]["equal"])
        self.assertEqual(result["0"]["missing"], 1)
        self.assertEqual(result["0"]["flags_xor"], {128: 1})
        self.assertTrue(result["0"]["same_excursions"])
        self.assertTrue(result["1"]["equal"])

    def test_no_trading_or_external_io(self):
        source = (Path(__file__).parents[1] / "mql5" / "LoadProbe.mq5").read_text()
        self.assertNotRegex(source, r"OrderSend|CTrade|WebRequest|SocketCreate|#include|#import")
