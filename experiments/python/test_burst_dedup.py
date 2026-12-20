"""BURST-05. Exact identity, retryable refusal and atomic acceptance on synthetic data."""
from contextlib import ExitStack
from dataclasses import replace
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from burst import fixture
from burst_buffer import append, Frame, pin, setup, usage
from burst_dedup import Producer, prepare
from burst_parallel import Scope, send_one
from burst_store import database
from delivery import DETAIL, TRADE, frame
from protocol_lab import Reject


class DedupTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(TemporaryDirectory()))
        self.scope = Scope("lab", 256, 256)
        setup(self.root, self.scope, 4096)
        self.db = stack.enter_context(database(self.root/"active.sqlite"))
        self.inbox = stack.enter_context(database(self.root/"inbox.sqlite"))
        prepare(self.db)
        self.p = Producer(self.db, self.scope)
        self.e = fixture(256)[0]

    def test_exact_repeat_pending_pinned_and_delivered(self):
        self.p.push(self.e)
        self.p.push(self.e)
        self.p.flush()
        body = pin(self.db, self.scope, TRADE)
        with database(self.root/"active.sqlite") as db:
            cold = Producer(db, self.scope)
            cold.push(self.e)
            cold.flush()
            self.assertEqual(cold.suppressed, 1)
        self.assertEqual(send_one(self.db, self.inbox, self.scope, TRADE), body)
        self.p.push(self.e)
        self.p.flush()
        self.assertEqual((self.p.suppressed, len(self.p.history)), (2, 1))

    def test_same_body_different_seq_is_distinct(self):
        self.p.push(self.e)
        self.p.push(replace(self.e, seq=2))
        self.p.flush()
        self.assertEqual(self.p.history[0].ids(self.scope), (1, 2))

    def test_no_cross_session_lookup(self):
        with self.assertRaises(Reject):
            Producer(self.db, replace(self.scope, session="other"))

    def test_conflict_recorded_without_altering_packet(self):
        self.p.push(self.e)
        self.p.flush()
        changed = replace(self.e, fact=replace(self.e.fact, position=88))
        with self.assertRaisesRegex(ValueError, "conflicting"):
            self.p.push(changed)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM conflicts").fetchone()[0], 1)
        self.assertEqual(pin(self.db, self.scope, TRADE), self.p.history[0])

    def test_conflict_in_pending_batch_is_not_a_repeat(self):
        self.p.push(self.e)
        with self.assertRaisesRegex(ValueError, "conflicting"):
            self.p.push(replace(self.e, fact=replace(self.e.fact, order=100)))
        self.assertEqual(self.p.suppressed, 0)

    def test_rejected_then_accepted_after_space_freed(self):
        d = Frame(DETAIL, 1, frame(1, DETAIL, 3840))
        append(self.db, self.scope, d)
        pin(self.db, self.scope, DETAIL)
        self.p.push(self.e)
        self.p.push(self.e)
        self.p.flush()
        self.assertEqual(len(self.p.history), 2)
        self.assertEqual(self.p.suppressed, 0)
        self.assertIsNone(self.db.execute("SELECT accepted_n FROM seen").fetchone()[0])
        send_one(self.db, self.inbox, self.scope, DETAIL)
        cold = Producer(self.db, self.scope)
        cold.push(self.e)
        cold.flush()
        self.assertEqual(self.db.execute("SELECT accepted_n FROM seen").fetchone()[0], 3)
        self.assertEqual(send_one(self.db, self.inbox, self.scope, TRADE).number, 3)

    def test_index_failure_also_rolls_back_packet(self):
        self.db.execute("CREATE TRIGGER cut BEFORE INSERT ON seen BEGIN SELECT RAISE(ABORT,'cut'); END")
        self.p.push(self.e)
        with self.assertRaises(sqlite3.IntegrityError):
            self.p.flush()
        self.assertEqual(usage(self.db), (0, 0))
        self.db.execute("DROP TRIGGER cut")
        self.p.flush()
        self.assertEqual(self.p.history[0].number, 1)

    def test_missing_accepted_body_blocks_suppression(self):
        self.p.push(self.e)
        self.p.flush()
        with self.db:
            self.db.execute("DELETE FROM frames")
        with self.assertRaises(Reject):
            self.p.push(self.e)
