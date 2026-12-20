import sqlite3
import threading
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from loopback import Handler, Run
from loopback_report import reconcile


class LoopbackTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.run_state = Run(Path(tmp.name) / "lab.sqlite")

    def test_receipt_identity(self):
        send = self.run_state.accept
        self.assertEqual(send(b"check:0:0", 0), (200, b"ACK:check:0:0", 0))
        self.assertEqual(send(b"lost:1:6", 1)[0], 0)
        self.assertEqual(send(b"lost:1:6", 2), (200, b"ACK:lost:1:6", 0))
        self.assertEqual(send(b"lost:1:7", 3)[0], 409)
        self.assertEqual(send(b"wrong:2:7", 4)[1], b"ACK:invalid")
        self.assertEqual(send(b"wrong:2:7", 5)[1], b"ACK:wrong:2:7")
        with closing(sqlite3.connect(self.run_state.path)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM receipts").fetchone()[0], 2)

    def test_failures_and_recovery(self):
        send = self.run_state.accept
        self.assertEqual(send(b"busy:1:0", 1)[0], 503)
        self.assertEqual(send(b"busy:1:0", 2)[0], 200)
        self.assertEqual(send(b"offline:2:1", 3)[0], 503)
        self.assertEqual(send(b"offline:2:1", 92.99)[0], 503)
        self.assertEqual(send(b"offline:2:1", 93)[0], 200)
        self.assertEqual(send(b"delay2000:3:1", 94)[2], 2)
        self.assertEqual(send(b"delay2000:3:1", 96)[2], 0)
        self.assertEqual(send(b"unknown:4:1", 97)[0], 400)

    def test_trace_distinguishes_commit_from_ack(self):
        trace = [["0", "sample:1:5", "1", "200", "0", "400", "true"],
                 ["900000", "lost:2:5", "1", "-1", "5203", "100", "false"]]
        receipts = {1: "sample:1:5", 2: "lost:2:5"}
        partial = reconcile(trace, receipts)
        self.assertTrue(partial["exact"])
        self.assertEqual(partial["acknowledged"], 1)
        trace.append(["901200", "lost:2:5", "2", "200", "0", "400", "true"])
        self.assertEqual(reconcile(trace, receipts)["acknowledged"], 2)
        self.assertFalse(reconcile(trace, {})["exact"])
        trace[-1][1] = "lost:2:6"
        with self.assertRaises(ValueError):
            reconcile(trace, receipts)

    def test_resume_preserves_identity(self):
        body = b"sample:1:101"
        self.run_state.accept(body, 0)
        restored = Run(self.run_state.path, resume=True)
        self.assertEqual(restored.accept(body, 1)[0], 200)
        self.assertEqual(restored.accept(b"sample:1:102", 2)[0], 409)

    def test_explicit_connection_close(self):
        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            server.run = self.run_state
            worker = threading.Thread(target=server.handle_request, daemon=True)
            worker.start()
            with closing(HTTPConnection("127.0.0.1", server.server_port, timeout=2)) as conn:
                conn.request("POST", "/lab", b"sample:1:101")
                response = conn.getresponse()
                self.assertEqual((response.version, response.status), (11, 200))
                self.assertEqual(response.getheader("Connection"), "close")
                self.assertEqual(response.read(), b"ACK:sample:1:101")
            worker.join(timeout=2)
