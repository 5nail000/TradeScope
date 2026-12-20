"""TICKS-15. Check experimental controls without assuming a speed or machine size."""
from contextlib import closing
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tick_package_profile import PHASES, TICKS, inputs, prepare, summarize, trial, verify
from tick_recovery import connect


class ProfileTests(unittest.TestCase):
    def test_isolated_phases_and_integrity_controls(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            first, images = prepare(root, (3,))
            pristine = tuple(p.read_bytes() for p in images[3])
            run = root/"test"
            row = trial(run, images[3], 3, first)
            self.assertEqual(tuple(p.read_bytes() for p in images[3]), pristine)
            self.assertEqual(tuple(row["phases"]), PHASES)
            self.assertGreater(row["packet"], 0)
            for phase in row["phases"].values():
                self.assertGreater(phase["wall_ms"], 0)
                self.assertGreaterEqual(phase["cpu_ms"], 0)
                self.assertGreater(phase["startup_ms"], 0)
                self.assertGreaterEqual(phase["peak"], phase["prior_peak"])
            files = tuple(run/p.name for p in images[3])
            with self.assertRaisesRegex(ValueError, "Missing arrivals"):
                verify(files, 3, first)
            with closing(connect(files[0])) as db, db:
                db.execute("UPDATE arrivals SET body=(SELECT body FROM arrivals WHERE n=1) WHERE n=2")
            with self.assertRaisesRegex(ValueError, "Wrong history"):
                verify(files, 5, first)

    def test_input_differs_only_in_one_flag(self):
        a, b = inputs()
        self.assertEqual((len(a.rows), len(b.rows)), (TICKS, TICKS))
        pairs = [(r, s) for r, s in zip(a.rows, b.rows, strict=True) if r != s]
        self.assertEqual(len(pairs), 1)
        r, s = pairs[0]
        self.assertEqual([i for i in range(len(r)) if r[i] != s[i]], [4])

    def test_protocol_rejects_mismatched_prefixes(self):
        for sizes in ((), (3, 1), (2,), (1, 1)):
            with self.assertRaises(ValueError):
                prepare(None, sizes)

    def test_medians_do_not_mix_phases_or_lengths(self):
        def sample(n, ms):
            return dict(prefix=n, before=n*10, sizes=[n, 2, 3], packet=17,
                        phases={phase: dict(wall_ms=ms+i, cpu_ms=i)
                                for i, phase in enumerate(PHASES)})
        rows = [sample(1, x) for x in (4, 100, 1)] + [sample(3, 8)]
        summary = summarize(rows)
        self.assertEqual(summary[1]["recover"]["wall_ms"], 5)
        self.assertEqual(summary[1]["retry"]["range_ms"], [3, 102])
        self.assertEqual(summary[3]["stage"]["wall_ms"], 8)
        altered = deepcopy(rows)
        altered[1]["sizes"][0] += 1
        with self.assertRaisesRegex(ValueError, "Unstable file sizes"):
            summarize(altered)
