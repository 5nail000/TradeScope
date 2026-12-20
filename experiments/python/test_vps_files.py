import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from evidence import observer_report
from vps_files import checksum, source_lines, summarize


def run(key, old):
    for i in range(1, 4):
        content = f"intact|127|{checksum(old[i])}" if i in old else "empty|0|-"
        yield f"journal TSVPS1 dummy TSQ1|{key}|before|{i}|{content}|6410|1"
    if len(old) < 3:
        slot = min(set(range(1, 4)) - set(old))
        yield f"TSQ1|{key}|seed|{slot}|intact|127|{checksum(key)}|6410|1"


class HostingTests(unittest.TestCase):
    def test_retention_and_overlapping_logs(self):
        first = list(run("1-1", {}))
        second = list(run("2-2", {1: "1-1"}))
        third = list(run("3-3", {1: "1-1", 2: "2-2"}))
        data = summarize(first + second + second + third)
        self.assertTrue(data["evidence_complete"])
        self.assertTrue(data["all_preserved"])
        self.assertEqual(data["duplicates"], 4)
        self.assertEqual(data["sessions"][-1]["retained"], [1, 2])

    def test_new_seed_cannot_mask_loss(self):
        data = summarize([*run("1-1", {}), *run("2-2", {})])
        self.assertTrue(data["evidence_complete"])
        self.assertEqual(data["sessions"][-1]["lost"], [1])
        self.assertEqual(data["sessions"][-1]["retained"], [])
        self.assertFalse(data["all_preserved"])

    def test_reverse_view_and_initial_snapshot(self):
        first = list(run("1-1", {}))
        self.assertIsNone(summarize(first)["all_preserved"])
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "journal.log"
            records = first + list(run("2-2", {1: "1-1"}))
            path.write_text("\n".join(reversed(records)), encoding="utf-16-le")
            self.assertTrue(summarize(source_lines([path], newest_first=True))["all_preserved"])
            self.assertIsNone(summarize(source_lines([path]))["all_preserved"])

    def test_missing_corrupt_or_local_evidence(self):
        data = list(run("1-1", {}))
        forged = data[-1].replace(checksum("1-1"), "A"*64)
        for invalid in [[], data[1:], data + [forged], data[:-1] + [forged],
                        data + ["TSQ1|broken"], [r[:-1]+"0" for r in data],
                        list(run("2-2", {1: "1-1"}))]:
            self.assertFalse(summarize(invalid)["evidence_complete"])

    def test_passive(self):
        folder = Path(__file__).parents[1] / "mql5"
        for name in ("TradeScopeVpsFiles.mq5", "Spool.mqh", "RecordDigest.mqh"):
            self.assertNotRegex((folder / name).read_text(),
                                r"OrderSend|CTrade|WebRequest|SocketCreate|#import|FILE_COMMON")


class WarmTests(unittest.TestCase):
    def test_progress_requires_both_symbols_before_capture(self):
        header = "start\t1\t0\t0\t0\tX\tY\t1\t2"
        pre = [f"warm\t{i}\t1\t1\t2\t10\t0\t900\ttrue" for i in range(2)]
        ready = "warm_ready\t300"
        windows = [f"window\t{i}\t250\t1\t2\t0\t0\t20" for i in range(2)]
        with TemporaryDirectory() as tmp:
            file = Path(tmp)/"data.tsv"

            def check(data):
                file.write_text("\n".join([header]+data+windows), encoding="utf-8")
                return observer_report(file)["warm_before_capture"]

            self.assertIsNone(check([]))
            self.assertTrue(check(pre+[ready]))
            self.assertFalse(check(pre[:1]+[ready]))
            self.assertFalse(check([windows[0]]+pre+[ready]))
            self.assertFalse(check([pre[0], pre[1].replace("\t10\t", "\t0\t"), ready]))
