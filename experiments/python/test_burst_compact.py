"""BURST-07. Only child processes touching disposable fixtures can stop abruptly."""
from contextlib import ExitStack, closing
from dataclasses import replace
from multiprocessing import get_context, parent_process
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import sqlite3
import unittest

from burst import fixture
from burst_buffer import append, confirm, pin, receive, setup
from burst_compact import CompactProducer, bounds, compact, initialize
from burst_dedup import prepare
from burst_parallel import Scope, auxiliary, send_one
from burst_store import database
from delivery import HEARTBEAT, SMALL, TRADE
from protocol_lab import Reject


def crash(path, scope, point):
    if parent_process() is None:
        raise RuntimeError("child required")

    def interrupt(stage):
        if stage == point:
            os._exit(79)

    with database(path) as db:
        compact(db, scope, interrupt)


class CompactTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(TemporaryDirectory()))
        self.path = self.root/"active.sqlite"
        self.scope = Scope("compact-test", 256, 256)
        setup(self.root, self.scope, SMALL)
        self.db = stack.enter_context(database(self.path))
        self.inbox = stack.enter_context(database(self.root/"inbox.sqlite"))
        prepare(self.db)
        initialize(self.db, self.scope)
        self.events = fixture(256)
        self.p = CompactProducer(self.db, self.scope, 2)

    def put(self, i):
        self.p.push(self.events[i])
        self.p.flush()
        return self.p.history[-1]

    def send(self):
        return send_one(self.db, self.inbox, self.scope, TRADE)

    def prime(self):
        for i in range(4):
            self.assertEqual(self.put(i), self.send())

    def numbers(self):
        return [r[0] for r in self.db.execute(
            "SELECT n FROM frames WHERE lane=? ORDER BY n", (TRADE,))]

    def test_independent_lanes_and_cold_allocator(self):
        pulse = auxiliary(HEARTBEAT, 1)
        append(self.db, self.scope, pulse)
        self.prime()
        self.assertEqual(compact(self.db, self.scope), 2)
        self.assertEqual(compact(self.db, self.scope), 0)
        self.assertEqual(self.numbers(), [3, 4])
        self.assertEqual(pin(self.db, self.scope, HEARTBEAT), pulse)
        self.p = CompactProducer(self.db, self.scope, 2)
        self.p.push(self.events[2])
        self.assertEqual(self.p.suppressed, 1)
        self.assertEqual(self.put(4).number, 5)
        self.assertEqual(self.send().number, 5)
        self.assertEqual(compact(self.db, self.scope), 1)
        self.assertEqual(bounds(self.db, self.scope), (3, 5))

    def test_crash_at_both_sides_of_commit_and_late_receipt(self):
        self.prime()
        head, tail, extra = self.put(4), self.put(5), self.put(6)
        self.assertEqual(pin(self.db, self.scope, TRADE), head)
        lost = receive(self.inbox, self.scope, head)
        for point in ("deleted", "checkpoint", "committed"):
            with self.subTest(point=point):
                child = get_context("spawn").Process(target=crash, args=(self.path, self.scope, point))
                child.start()
                try:
                    child.join(20)
                    self.assertEqual(child.exitcode, 79)
                finally:
                    if child.is_alive():
                        child.terminate()
                        child.join()
                    child.close()
                through = 4 if point == "committed" else 0
                with database(self.path) as db:
                    cold = CompactProducer(db, self.scope, 2)
                    self.assertEqual(bounds(db, self.scope), (through, 7))
                    self.assertEqual(self.numbers(), list(range(through+1, 8)))
                    self.assertEqual(pin(db, self.scope, TRADE), head)
                    cold.push(self.events[6])
                    self.assertEqual(cold.suppressed, 1)
        self.assertEqual(self.send(), head)
        self.assertEqual(pin(self.db, self.scope, TRADE), tail)
        with self.assertRaises(Reject):
            confirm(self.db, self.scope, head, lost)
        self.assertEqual(self.send(), tail)
        self.assertEqual(self.send(), extra)
        self.assertEqual(self.inbox.execute("SELECT COUNT(*) FROM observations").fetchone(), (7,))

    def test_retired_ack_cannot_free_new_head(self):
        self.prime()
        prior = self.p.history[0]
        self.assertEqual(compact(self.db, self.scope), 2)
        head = self.put(4)
        self.assertEqual(pin(self.db, self.scope, TRADE), head)
        for candidate in (prior, head):
            with self.assertRaises(Reject):
                confirm(self.db, self.scope, candidate, prior.receipt(self.scope))
        self.assertEqual(self.send(), head)

    def test_gap_or_missing_checkpoint_fails_closed(self):
        self.prime()
        for change in ("DELETE FROM frames WHERE n=2", "DELETE FROM frames WHERE n=4",
                       "DELETE FROM progress", "UPDATE progress SET through=1",
                       "UPDATE frames SET reply=X'01' WHERE n=1",
                       "UPDATE seen SET accepted_n=3 WHERE seq='4'",
                       "UPDATE seen SET accepted_n=99 WHERE seq='4'"):
            with self.subTest(change=change):
                with closing(sqlite3.connect(":memory:")) as altered:
                    self.db.backup(altered)
                    with altered:
                        altered.execute(change)
                    with self.assertRaises(Reject):
                        compact(altered, self.scope)
                    with self.assertRaises(Reject):
                        CompactProducer(altered, self.scope, 2)

    def test_failed_issue_rolls_back_index_and_counter(self):
        self.prime()
        compact(self.db, self.scope)
        self.db.execute("""CREATE TRIGGER stop_issue BEFORE UPDATE OF issued ON progress
                        BEGIN SELECT RAISE(ABORT,'cut'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            self.put(4)
        self.assertEqual(self.numbers(), [3, 4])
        self.assertEqual(bounds(self.db, self.scope), (2, 4))
        self.assertEqual(self.db.execute("SELECT seq FROM seen ORDER BY seq").fetchall(),
                         [("3",), ("4",)])
        self.db.execute("DROP TRIGGER stop_issue")
        self.p.flush()
        self.assertEqual(self.send().number, 5)

    def test_replay_of_retired_event_in_new_packet_credits_once(self):
        self.prime()
        compact(self.db, self.scope)
        self.p = CompactProducer(self.db, self.scope, 2)
        self.assertEqual(self.put(0).number, 5)
        self.assertEqual(self.send().number, 5)
        self.assertEqual(self.inbox.execute("SELECT COUNT(*) FROM observations").fetchone(), (4,))

    def test_overflow_is_a_barrier(self):
        self.prime()
        with self.db:
            self.db.execute("UPDATE budget SET capacity=257")
        self.put(4)
        with self.db:
            self.db.execute("UPDATE budget SET capacity=?", (SMALL,))
        for i in range(5, 9):
            self.assertEqual(self.put(i), self.send())
        self.assertEqual(compact(self.db, self.scope), 4)
        self.assertEqual(self.numbers(), [5, 6, 7, 8, 9])
        self.assertEqual(self.db.execute("SELECT state FROM frames WHERE n=5").fetchone(),
                         ("overflow",))
        self.assertEqual(compact(self.db, self.scope), 0)

    def test_foreign_scope_or_nonempty_reseed_denied(self):
        self.prime()
        for scope in (replace(self.scope, session="other"), replace(self.scope, last=257)):
            with self.assertRaises(Reject):
                compact(self.db, scope)
        with self.assertRaises(Reject):
            initialize(self.db, self.scope)
        self.assertEqual(self.numbers(), [1, 2, 3, 4])
