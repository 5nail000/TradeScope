"""BURST-03. No terminal. Temporary SQLite and local process barriers only."""
from contextlib import ExitStack
from dataclasses import replace
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from burst import fixture
from burst_buffer import RESERVE, Frame, append, confirm, pin, receive, setup, usage
from burst_parallel import Scope, run
from burst_store import batches, database
from delivery import BODY, DETAIL, HEARTBEAT, SMALL, TRADE, frame
from protocol_lab import Reject


def detail(n, size):
    return Frame(DETAIL, n, frame(n, DETAIL, size))


class BufferTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(TemporaryDirectory()))
        bodies = list(batches("test", fixture(256)))
        self.scope = Scope("test", 256, len(bodies))
        self.trade = Frame(TRADE, 1, bodies[0])
        self.stack = stack

    def open(self, regular):
        setup(self.root, self.scope, regular+RESERVE)
        self.db = self.stack.enter_context(database(self.root/"active.sqlite"))
        self.inbox = self.stack.enter_context(database(self.root/"inbox.sqlite"))

    def put(self, value):
        return append(self.db, self.scope, value)

    def test_exact_limit_plus_one_and_reserved_pulse(self):
        self.open(1024)
        self.assertTrue(self.put(detail(1, 512)))
        self.assertFalse(self.put(detail(2, 513)))
        self.assertTrue(self.put(detail(3, 512)))
        pulse = Frame(HEARTBEAT, 1, frame(1, HEARTBEAT, RESERVE))
        self.assertTrue(self.put(pulse))
        self.assertEqual(usage(self.db), (1024, RESERVE))
        self.assertFalse(self.put(Frame(HEARTBEAT, 2, frame(2, HEARTBEAT, 128))))
        self.assertEqual(pin(self.db, self.scope, HEARTBEAT), pulse)
        self.assertFalse(self.db.in_transaction)
        confirm(self.db, self.scope, pulse, receive(self.inbox, self.scope, pulse))
        self.assertEqual(usage(self.db), (1024, 0))

    def test_body_limit_and_wrong_frame_header(self):
        self.open(BODY*2)
        self.assertTrue(self.put(detail(1, BODY)))
        for bad in (Frame(DETAIL, 2, detail(2, BODY).raw+b"x"),
                    Frame(DETAIL, 2, frame(3, DETAIL))):
            with self.assertRaises(Reject):
                self.put(bad)
        self.assertEqual(usage(self.db), (BODY, 0))

    def test_waiting_detail_evicted_newest_first(self):
        self.open(len(self.trade.raw)+100)
        self.put(detail(1, 100))
        self.put(detail(2, 200))
        self.assertTrue(self.put(self.trade))
        self.assertEqual(self.db.execute("SELECT n,state FROM frames WHERE lane=? ORDER BY n",
                                         (DETAIL,)).fetchall(), [(1, "waiting"), (2, "evicted")])

    def test_pinned_head_cannot_be_evicted_even_after_restart(self):
        self.open(len(self.trade.raw)+99)
        first = detail(1, 100)
        self.put(first)
        self.put(detail(2, 100))
        self.assertEqual(pin(self.db, self.scope, DETAIL), first)
        with database(self.root/"active.sqlite") as other:
            self.assertFalse(append(other, self.scope, self.trade))
            self.assertEqual(pin(other, self.scope, DETAIL), first)
        self.assertEqual(usage(self.db), (200, 0))
        self.assertEqual(self.db.execute("SELECT state FROM frames WHERE lane=?", (TRADE,)).fetchone(),
                         ("overflow",))

    def test_eviction_and_insertion_rollback_together(self):
        self.open(len(self.trade.raw))
        self.put(detail(1, 500))
        self.db.execute("CREATE TRIGGER stop BEFORE INSERT ON frames BEGIN SELECT RAISE(ABORT,'cut'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            self.put(self.trade)
        self.assertEqual(pin(self.db, self.scope, DETAIL), detail(1, 500))

    def test_wrong_session_unpinned_or_stale_ack_does_not_free_next(self):
        self.open(512)
        first = detail(1, 256)
        self.put(first)
        self.put(detail(2, 256))
        ack = first.receipt(self.scope)
        with self.assertRaises(Reject):
            confirm(self.db, self.scope, first, ack)
        pin(self.db, self.scope, DETAIL)
        with self.assertRaises(Reject):
            confirm(self.db, self.scope, first, first.receipt(replace(self.scope, session="other")))
        self.assertEqual(usage(self.db), (512, 0))
        confirm(self.db, self.scope, first, ack)
        self.assertEqual(pin(self.db, self.scope, DETAIL), detail(2, 256))
        with self.assertRaises(Reject):
            confirm(self.db, self.scope, first, ack)
        self.assertEqual(usage(self.db), (256, 0))

    def test_wrong_ordinal_and_corrupted_head_do_not_advance(self):
        self.open(512)
        with self.assertRaises(Reject):
            self.put(detail(2, 100))
        self.put(detail(1, 100))
        with self.db:
            self.db.execute("UPDATE frames SET raw=X'AA'")
        with self.assertRaises(Reject):
            pin(self.db, self.scope, DETAIL)
        self.assertEqual(self.db.execute("SELECT state FROM frames").fetchone(), ("waiting",))

    def test_wrong_trade_ack_preserves_body_across_retry(self):
        self.open(len(self.trade.raw))
        self.put(self.trade)
        pin(self.db, self.scope, TRADE)
        ack = receive(self.inbox, self.scope, self.trade)
        with self.assertRaises(Reject):
            confirm(self.db, self.scope, self.trade, ack+b"!")
        again = pin(self.db, self.scope, TRADE)
        self.assertEqual(again, self.trade)
        confirm(self.db, self.scope, again, receive(self.inbox, self.scope, again))
        self.assertEqual(self.inbox.execute("SELECT COUNT(*) FROM observations").fetchone(), (64,))
        self.assertEqual(usage(self.db), (0, 0))


class ConcurrentTests(unittest.TestCase):
    def test_overflow_during_lost_ack_and_new_arrivals(self):
        result = run(SMALL, "mixed", DETAIL, True)
        self.assertEqual(result["source_gaps"], 120)
        self.assertLessEqual(result["peak"], SMALL)
        self.assertEqual(result["evicted"], 1)
        self.assertGreater(result["overflow_gaps"], 0)
        self.assertEqual(result["unique"]+result["overflow_gaps"], 1928)
        self.assertEqual(result["restored"]+result["missing_sl"], 2048-result["unique"])
        self.assertEqual(result["net_cents"], 42240)
