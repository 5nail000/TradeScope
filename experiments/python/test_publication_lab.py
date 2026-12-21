"""Independent connections and controlled clocks. No external data or terminals."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest

from publication_lab import Publication
from publication_process import run
from revision_cases import A, B, ORDER, FIX


class ProcessTests(unittest.TestCase):
    def test_process_crash_retry_and_old_worker_return(self):
        for journal in ("delete", "wal"):
            with self.subTest(journal=journal):
                result = run(count=51, packets=5, spacing=.001, journal=journal)
                self.assertEqual(result["published_lines"], 55)
                self.assertEqual(result["pages"], 3)
                for mode in ("baseline", "concurrent"):
                    self.assertGreaterEqual(result[mode]["p95_ms"], 0)
                    self.assertIn(result[mode]["peak_waiting"], range(5))

    def test_reject_incomplete_measurement(self):
        for args in ((1, 2, .001), (2, 1, .001), (2, 2, 0)):
            with self.assertRaises(ValueError):
                run(*args)


class PublicationTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)/"work.sqlite"
        self.now = 1
        self.api = self.connect()
        self.addCleanup(self.api.close)

    def connect(self):
        return Publication(self.path, lambda: self.now)

    def post(self):
        self.assertEqual(self.api.ingest("initial", [ORDER, A]), "ack")

    def test_correction_arrives_during_calculation_and_old_worker_finishes_last(self):
        self.post()
        calculating, resume = Event(), Event()

        class Slow(Publication):
            @staticmethod
            def calculate(inputs):
                calculating.set()
                if not resume.wait(15):
                    raise TimeoutError("Receiver blocked")
                return Publication.calculate(inputs)

        def worker():
            with closing(Slow(self.path, lambda: self.now)) as slow:
                return slow.publish(slow.claim("lab", 60))

        with ThreadPoolExecutor(max_workers=1) as pool:
            result = pool.submit(worker)
            try:
                self.assertTrue(calculating.wait(10))
                self.assertEqual(self.api.ingest("fix", [FIX], confirmed=True), "ack")
                with closing(self.connect()) as other:
                    self.assertTrue(other.publish(other.claim("lab", 60)))
                self.assertEqual(self.api.read("lab")["cents"], 1800)
            finally:
                resume.set()
            self.assertFalse(result.result(timeout=10))
        self.assertEqual(self.api.read("lab")["lines"], [["deal", "1", 1, 1800]])
        self.assertEqual(self.api.db.execute("SELECT count(*) FROM results").fetchone()[0], 1)

    def test_retry_expiration_and_crash_before_pointer_swap(self):
        self.post()
        old = self.api.claim("lab", 10)
        self.assertIsNone(self.api.claim("lab", 20))
        self.now += 10
        self.assertFalse(self.api.publish(old))
        with closing(self.connect()) as retry:
            fresh = retry.claim("lab", 20)
            self.assertEqual(old.generation, fresh.generation)
            self.assertGreater(fresh.attempt, old.attempt)
            self.assertFalse(self.api.publish(old))
            with self.assertRaises(InterruptedError):
                retry.publish(fresh, interrupt=True)
        self.assertIsNone(self.api.read("lab"))
        self.assertEqual(self.api.db.execute("SELECT count(*) FROM results").fetchone()[0], 0)
        self.now += 20
        replacement = self.api.claim("lab", 10)
        self.assertTrue(self.api.publish(replacement))
        self.assertFalse(self.api.publish(replacement))
        self.assertIsNone(self.api.claim("lab", 10))

    def test_ingest_and_job_are_atomic_after_lost_reply_and_duplicate_sources(self):
        with self.assertRaises(InterruptedError):
            self.api.ingest("initial", [ORDER, A], fail="before")
        self.assertIsNone(self.api.claim("lab", 10))
        with self.assertRaises(InterruptedError):
            self.api.ingest("initial", [ORDER, A], fail="after")
        with closing(self.connect()) as worker:
            job = worker.claim("lab", 10)
            self.post()
            self.assertEqual(self.api.ingest("second", [B]), "ack")
            self.assertTrue(worker.publish(job))
            self.assertEqual(worker.read("lab")["cents"], 2000)
            self.assertIsNone(worker.claim("lab", 10))

    def test_pin_old_result_and_never_serve_disputed_money(self):
        self.post()
        self.assertTrue(self.api.publish(self.api.claim("lab", 10)))
        first = self.api.read("lab")
        cash = replace(A, uid="adj", seq=7, kind="adjustment", ticket="8", cents=-10, parent="")
        self.api.ingest("charge", [cash])
        pending = self.api.claim("lab", 10)
        self.assertEqual(self.api.read("lab")["status"], "stale")
        self.assertEqual(self.api.ingest("bad", [replace(B, cents=3000)]), "conflict")
        self.assertFalse(self.api.publish(pending))
        self.assertIsNone(self.api.claim("lab", 10))
        self.assertEqual(self.api.read("lab"), dict(generation=first["generation"], status="disputed",
                                                   cents=None, lines=None))
        self.api.ingest("fix", [FIX], confirmed=True)
        self.assertTrue(self.api.publish(self.api.claim("lab", 10)))
        current = self.api.read("lab")
        self.assertEqual(current["cents"], 1790)
        self.assertEqual(current["cents"], sum(r[-1] for r in current["lines"]))
        self.assertEqual(self.api.read("lab", first["generation"]), dict(first, status="stale"))
        with self.assertRaises(LookupError):
            self.api.read("lab", pending.generation)
        with self.assertRaises(LookupError):
            self.api.read("other", first["generation"])

    def test_unknown_and_cancelled_amounts_are_distinct(self):
        self.api.ingest("unpriced", [ORDER, replace(A, cents=None)])
        self.assertTrue(self.api.publish(self.api.claim("lab", 1)))
        self.assertIsNone(self.api.read("lab")["cents"])
        self.api.ingest("cancel", [replace(FIX, state="cancelled", cents=0)], confirmed=True)
        self.assertTrue(self.api.publish(self.api.claim("lab", 1)))
        self.assertEqual(self.api.read("lab")["cents"], 0)

    def test_dispute_before_first_result_does_not_block_another_account(self):
        self.post()
        self.assertEqual(self.api.ingest("bad", [replace(B, cents=50)]), "conflict")
        self.assertEqual(self.api.read("lab")["status"], "disputed")
        self.assertIsNone(self.api.claim("lab", 10))
        order = replace(ORDER, account="second", agent="other", uid="other-order")
        deal = replace(A, account="second", agent="other", uid="other-deal", cents=50)
        self.api.ingest("other", [order, deal])
        self.assertTrue(self.api.publish(self.api.claim("second", 10)))
        self.assertEqual(self.api.read("second")["cents"], 50)
        self.assertIsNone(self.api.read("lab")["cents"])
