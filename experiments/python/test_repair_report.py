"""Synthetic WARM-22 gate intervals and resealed delivery faults."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from recover_report import seal
from repair_report import gate_times, markers


def clocks():
    entries = {3:[[3, 1, 1, 4, 5, 6, 8, 70, 71, 72, 75, 76]]}
    tries = {3:[[3, 1, 1, 3, 10, 12, 0], [3, 1, 1, 65, 67, 70, 1]]}
    return entries, tries


class RetryTests(unittest.TestCase):
    def test_exact_split_including_callback_overhead(self):
        result = gate_times(*clocks())
        self.assertEqual(result["slowest"], dict(tag="1_1_3", wait_us=62, calls_us=5,
                                              overhead_us=4, retry_gaps_us=[53]))
        self.assertEqual((result["first_try"], result["attempts"]), (0, 2))

    def test_incomplete_or_extra_attempts(self):
        for index in (0, 1, 2):
            entries, tries = clocks()
            if index < 2:
                del tries[3][index]
            else:
                tries[3].append(tries[3][-1])
            with self.assertRaises(ValueError):
                gate_times(entries, tries)

    def test_wrong_owner_clock_or_claimed_success(self):
        for i, j, value in ((0, 0, 8), (1, 1, 2), (1, 2, 0), (0, 3, 6), (0, 4, 7),
                            (1, 3, 10), (1, 5, 69), (0, 6, 1), (1, 6, 0)):
            entries, tries = clocks()
            tries[3][i][j] = value
            with self.assertRaises(ValueError):
                gate_times(entries, tries)

    def test_deliberately_parked_reader_excluded(self):
        entries, tries = clocks()
        entries[8] = [[8, 1, 0, 0, 1, 4, 8, 500, 0, 0, 511, 512]]
        tries[8] = [[8, 1, 0, 490, 493, 500, 1]]
        self.assertEqual(gate_times(entries, tries)["wait"]["max_us"], 62)

    def test_passive_program(self):
        for name in ("RepairProbe.mqh", "RepairWarm.mq5", "EntryProbe.mqh",
                     "RecoverWarm.mq5", "SplitGate.mqh"):
            code = (Path(__file__).parents[1]/"mql5"/name).read_text(encoding="utf-8")
            self.assertNotRegex(code, r"OrderSend|OrderCheck|CTrade|WebRequest|SocketCreate|#import|SymbolSelect")


class RestoreTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.ctx = "A"*64
        self.grants = {"1_0_0":(2, 4, 10, 30, 40, 50)}
        self.write("lost", "2:1:100:11")
        self.write("restored", "2:2:3:150:25")
        self.write("late", "1")
        self.write("ignored", "4:45")

    def write(self, kind, value):
        key = kind+"_1_0_0"
        raw = seal(f"{self.ctx}:{key}:{value}")+"\r\n"
        (self.root/(key+".txt")).write_bytes(raw.encode("ascii"))

    def test_repair_with_original_grant(self):
        result = markers(self.root, self.ctx, self.grants)
        self.assertEqual(result["delayed_refused"], 1)
        self.assertEqual(result["resend_us"]["max_us"], 50)

    def test_wrong_token_same_turn_bad_snapshot_or_clock(self):
        for value in ("3:2:3:150:25", "2:1:3:150:25", "2:3:3:150:25", "2:2:4:150:25",
                      "2:2:1:150:25", "2:2:3:99:25", "2:2:3:150:31", "2:2:3:150:9"):
            self.write("restored", value)
            with self.assertRaises(ValueError):
                markers(self.root, self.ctx, self.grants)

    def test_duplicate_outside_lifetime_or_foreign_entry(self):
        for value in ("4:39", "4:51", "5:45"):
            self.write("ignored", value)
            with self.assertRaises(ValueError):
                markers(self.root, self.ctx, self.grants)

    def test_missing_seal_or_extra_evidence(self):
        with self.assertRaises(ValueError):
            markers(self.root, "C"*64, self.grants)
        self.write("lost_extra", "1")
        with self.assertRaisesRegex(ValueError, "Unexpected repair"):
            markers(self.root, self.ctx, self.grants)
