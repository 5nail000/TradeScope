"""Synthetic checks of lock intervals and the WARM-13 transition proof."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from integrity_report import inspect
from split_timing import rotation
from test_integrity_report import fake_run


class SplitTests(unittest.TestCase):
    def test_longest_hold_differs_from_total(self):
        for mode, longest, total, wait in ((4,305,305,None),(0,140,250,5)):
            with self.subTest(mode=mode), TemporaryDirectory() as tmp:
                folder = Path(tmp)
                ref = fake_run(folder, mode, True)
                stats = inspect(folder, ref, split=True)
                self.assertEqual(stats["hold_median_us"], longest)
                self.assertEqual(stats["hold_max_us"], longest)
                self.assertEqual(stats["total_locked_median_us"], total)
                self.assertEqual(stats["reacquire_max_us"], wait)
                self.assertEqual(stats["payload_median_us"], 50)

    def test_unmatched_intervals_rejected(self):
        for old, new in (("after", "before"), ("110", "99"), ("140", "-1"),
                         ("payload\t7\t1", "payload\t7\t2"), ("wait", "other")):
            with self.subTest(old=old), TemporaryDirectory() as tmp:
                folder = Path(tmp)
                ref = fake_run(folder, split=True)
                log = folder / "worker_10.tsv"
                log.write_text(log.read_text().replace(old, new, 1))
                with self.assertRaises(ValueError):
                    inspect(folder, ref, split=True)

    def test_refuse_unproven_timings(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            ref = fake_run(folder)
            with self.assertRaises(ValueError):
                inspect(folder, ref, split=True)

    def test_rotation_requires_second_chart_and_new_generation(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            ref = fake_run(folder)
            history = [("round",0,1,-1,-1,0), ("grant",1,1,0,0,0),
                       ("discard",6,1,0,0,5), ("round",7,2,-1,-1,0)]
            attempts = {(1,0):dict(slot=0,status="candidate",enter=2,read=3,decision=4,leave=5)}
            markers = dict(probe="1_0_0",accessible="1_0_0",rotate="1_0_0",rotated="1_0_0:denied:2")
            markers["offer_1_0_0"] = (folder/"offer_1_0_0.txt").read_text().split(":",2)[2].split("|")[0]
            def marker(key,value):
                if markers.get(key) != value:
                    raise ValueError("Missing proof")
            def verify():
                rotation(folder,ref,marker,history,attempts)
            verify()
            for index,replacement in ((2,("accept",6,1,0,0,2)), (2,("discard",3,1,0,0,5)),
                                      (3,("round",7,1,-1,-1,0))):
                old = history[index]
                history[index] = replacement
                with self.assertRaises(ValueError):
                    verify()
                history[index] = old
            for key in list(markers):
                old = markers.pop(key)
                with self.assertRaises(ValueError):
                    verify()
                markers[key] = old
