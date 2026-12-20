from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from split_report import publications, queue_stats


class SplitTests(unittest.TestCase):
    def test_ticks_continue_after_timeout(self):
        trace = [["1000","delay2000:1:2","1","1003","5203","1001000","false"],
                 ["3100","delay2000:1:2","2","200","0","4000","true"],
                 ["3250","sample:2:5","1","200","0","5000","true"]]
        events = [(950,2,250000),(1200,1,250000),(1450,0,250000),
                  (1700,2,250000),(1950,0,250000)]
        files = {1:(950,2), 2:(1950,5)}
        q = queue_stats(files, trace, events)
        self.assertTrue(q["aligned"])
        self.assertEqual(q["peak_unconfirmed"], 2)
        self.assertEqual(q["windows"][0]["collector_calls"], 4)
        self.assertEqual(q["windows"][0]["ticks"], 3)
        self.assertEqual(q["windows"][0]["published"], 1)
        self.assertEqual(q["windows"][0]["backlog_at_retry"], 2)
        self.assertEqual(q["windows"][0]["backlog_ack_ms"], 1254)
        self.assertEqual(q["pending"], 0)
        self.assertFalse(queue_stats(files, trace[:-1], events)["aligned"])
        self.assertFalse(queue_stats(files, trace, events[:-1])["aligned"])

    def test_file_identity(self):
        with TemporaryDirectory() as td:
            path = Path(td)
            (path / "pending_3.txt").write_text("3:3000:9")
            (path / "ok_1.txt").write_text("1:700:5")
            self.assertEqual(publications(path), {1:(700,5)})
            (path / "ok_2.txt").write_text("3:1700:6")
            with self.assertRaises(ValueError):
                publications(path)

    def test_network_only_in_sender(self):
        root = Path(__file__).parents[1] / "mql5"
        for name in ("SplitProbe.mq5", "LoadProbe.mq5", "SplitSender.mq5", "LocalExchange.mqh"):
            code = (root / name).read_text()
            self.assertNotRegex(code, r"OrderSend|CTrade|#import|SocketCreate")
            if name in ("SplitProbe.mq5", "LoadProbe.mq5"):
                self.assertNotRegex(code, r"WebRequest|LocalExchange|https?://")
        self.assertIn('http://127.0.0.1:8000/lab', (root / "LocalExchange.mqh").read_text())
