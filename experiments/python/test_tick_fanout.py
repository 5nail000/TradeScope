"""TICKS-18. Fixed workers, independent outputs, aggregate memory and time controls."""
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tick_deferred_profile import hashes
from tick_fanout import metrics, prepare, run, trial


class FanoutTests(unittest.TestCase):
    def test_batch_times_and_cpu_do_not_include_startup(self):
        rows = [dict(state="invalid", start_ms=0, end_ms=1, cpu_ms=1),
                dict(state="recovered", start_ms=1, end_ms=40, cpu_ms=30),
                dict(state="recovered", start_ms=0, end_ms=30, cpu_ms=20)]
        result = metrics(dict(rows=rows, startup_ms=999, initial_bytes=3*2**20, peak_bytes=7*2**20))
        self.assertEqual((result["first"], result["median"], result["last"]), (30, 35, 40))
        self.assertEqual((result["total"], result["cpu"], result["startup"]), (40, 51, 999))
        self.assertEqual((result["peak"], result["growth"]), (7, 4))
        self.assertAlmostEqual(result["cores"], 51/40)

    def test_invalid_limit_rejected_before_spawn(self):
        for limit in (-1, 0, 3):
            with self.assertRaisesRegex(ValueError, "Bad limit"):
                run([(), ()], limit)

    def test_no_success_is_not_zero_latency(self):
        with self.assertRaisesRegex(ValueError, "No successful"):
            metrics(dict(rows=[dict(state="invalid")]))

    @unittest.skipUnless(sys.platform == "win32" or sys.platform.startswith("linux"), "RSS sampler")
    def test_serial_and_parallel_bad_middle_symbol(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            templates = prepare(root, 3)
            reference = {}
            control = trial(root/"serial", templates, 1, reference)
            self.assertEqual(control["concurrency"], 1)
            self.assertEqual(len(set(reference.values())), 3)
            for i in (1, 2):
                self.assertGreaterEqual(control["rows"][i]["start_ms"], control["rows"][i-1]["end_ms"])
            faulty = trial(root/"parallel", templates, 3, reference, bad=1)
            self.assertEqual([r["state"] for r in faulty["rows"]], ["recovered", "invalid", "recovered"])
            for sample in (control, faulty):
                self.assertGreater(sample["readings"], 0)
                self.assertGreaterEqual(sample["peak_bytes"], sample["initial_bytes"])
                self.assertGreater(sample["initial_bytes"], 0)
            for paths, _, _, original in templates:
                self.assertEqual(hashes(paths), original)
