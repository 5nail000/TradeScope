from pathlib import Path
import hashlib
import tempfile
import unittest

from recovery_report import inspect
from loopback import Run


def sealed(value):
    body = value.encode()
    return body + b"|" + hashlib.sha256(body).hexdigest().upper().encode()


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)

    def seed(self):
        (self.folder / "manifest.txt").write_bytes(sealed("REC1:6:100"))
        for i in range(1, 7):
            prefix = "ok" if i <= 3 else "pending"
            (self.folder / f"{prefix}_{i}.txt").write_bytes(sealed(f"{i}:{i*1000}:{i*10}"))

    def test_missing_queue_is_not_empty_success(self):
        data = inspect(self.folder)
        self.assertFalse(data["complete"])
        self.assertEqual(data["missing"], [1, 2, 3, 4, 5, 6])

    def test_truncated_last_record(self):
        self.seed()
        self.assertTrue(inspect(self.folder)["complete"])
        last = self.folder / "pending_6.txt"
        last.write_bytes(last.read_bytes()[:-1])
        data = inspect(self.folder)
        self.assertEqual(data["damaged"], [6])
        self.assertFalse(data["complete"])

    def test_conflicting_or_noncontiguous_acks(self):
        self.seed()
        old = self.folder / "pending_5.txt"
        new = self.folder / "ok_5.txt"
        new.write_bytes(old.read_bytes())
        self.assertEqual(inspect(self.folder)["damaged"], [5])
        old.unlink()
        self.assertFalse(inspect(self.folder)["complete"])

    def test_same_id_different_body_after_restart(self):
        path = self.folder / "recovery.sqlite"
        original = b"lost:4:40"
        self.assertEqual(Run(path).accept(original, 0)[0], 0)
        receiver = Run(path, resume=True)
        self.assertEqual(receiver.accept(b"lost:4:41", 100)[0], 409)
        self.assertEqual(receiver.accept(original, 101), (200, b"ACK:"+original, 0))

    def test_lab_scope(self):
        folder = Path(__file__).parents[1] / "mql5"
        for name in ("RecoveryProbe.mq5", "Spool.mqh", "LocalExchange.mqh"):
            self.assertNotRegex((folder / name).read_text(), r"OrderSend|CTrade|#import|SocketCreate")
