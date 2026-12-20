import unittest
from pathlib import Path

from vps_report import summarize


def series():
    for i in range(9):
        state = "start" if i == 0 else "end" if i == 8 else "pulse"
        yield f"journal\tTSVPS1|100-200|{i}|{state}|6414|1|{i*15000}|1|0|{i*15}|1000|0|0|0|0|1"


class ProbeTests(unittest.TestCase):
    def test_weekend_and_overlapping_exports(self):
        rows = list(series())
        data = summarize(["other expert"] + rows[4:] + rows)
        self.assertTrue(data["complete"])
        self.assertEqual(data["sessions"][0]["duplicates"], 5)
        self.assertEqual(data["sessions"][0]["ticks"], 0)
        self.assertNotIn("100-200", str(data))

    def test_partial_invalid_or_local(self):
        rows = list(series())
        cases = ([], rows[:-1], rows[1:], rows[:4]+rows[5:],
                 rows + ["TSVPS1|damaged"], rows + [rows[-1][:-1]+"2"],
                 [s.replace("|6414|1|", "|6414|0|") for s in rows])
        for data in cases:
            self.assertFalse(summarize(data)["complete"])

    def test_no_trading_network_or_disk_access(self):
        text = (Path(__file__).parents[1] / "mql5" / "TradeScopeVpsProbe.mq5").read_text()
        self.assertNotRegex(text, r"OrderSend|CTrade|#include|#import|WebRequest|Socket|FileOpen")
        self.assertIn("ACCOUNT_TRADE_MODE_DEMO", text)
        self.assertIn("TERMINAL_VPS", text)
