import hashlib
import unittest

from delivery import (BODY, CAP, DETAIL, SMALL, Queue, frame, laboratory,
                      post, snapshot)


class Limits(unittest.TestCase):
    def test_queue_boundaries(self):
        for limit in (SMALL, CAP):
            with self.subTest(limit=limit):
                q = Queue(limit)
                for i in range(limit // BODY - 1):
                    self.assertTrue(q.put(frame(i, size=BODY)))
                self.assertTrue(q.put(frame(600, size=BODY - 127)))
                self.assertFalse(q.put(frame(601, size=128)))
                self.assertEqual(q.used, limit - 127)
                self.assertEqual(q.gaps, {"trade": 1})
                self.assertTrue(q.put(frame(602, size=127)))
                self.assertEqual(q.peak, limit)

    def test_priority_and_pin(self):
        q = Queue(256)
        q.put(frame(1, DETAIL))
        q.put(frame(2, DETAIL))
        q.pinned = True
        self.assertTrue(q.put(frame(3)))
        self.assertEqual(list(q.pending), [frame(1, DETAIL), frame(3)])
        self.assertFalse(q.put(frame(4)))
        self.assertEqual(q.gaps, {"detail": 1, "trade": 1})
        self.assertEqual(q.used, 256)


class HTTPS(unittest.TestCase):
    def test_body_boundaries_and_conflict(self):
        with laboratory() as lab:
            body = frame(1, size=BODY)
            self.assertEqual(post(lab, body), "ack")
            self.assertEqual(post(lab, body + b"x"), "413")
            self.assertEqual(post(lab, frame(1)), "409")
            self.assertEqual(snapshot(lab), ({1: hashlib.sha256(body).digest()}, 1))
            with self.assertRaises(ValueError):
                frame(2, size=BODY+1)

    def test_rollback_and_lost_ack(self):
        with laboratory() as lab:
            q = Queue(SMALL)
            q.put(frame(1))
            for mode, status, count in [
                ("rollback", "503", 0), ("503", "503", 0),
                ("lost_ack", "disconnected", 1), ("wrong", "invalid_ack", 1),
                ("unexpected", "invalid_ack", 1), ("ok", "ack", 1)
            ]:
                lab.mode = mode
                self.assertEqual(q.attempt(lab), status)
                self.assertEqual(q.used, 0 if mode == "ok" else 128)
                self.assertEqual(snapshot(lab)[1], count)
