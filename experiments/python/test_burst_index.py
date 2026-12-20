"""BURST-06. Synthetic records and disposable SQLite files only."""
from contextlib import ExitStack
from dataclasses import replace
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from burst import fixture
from burst_buffer import pin, receive, setup
from burst_dedup import prepare
from burst_index import BoundedProducer
from burst_parallel import Scope, send_one
from burst_store import database
from delivery import SMALL, TRADE
from protocol_lab import Reject


class IndexTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(TemporaryDirectory()))
        self.scope = Scope("stream", 256, 256)
        setup(self.root, self.scope, SMALL)
        self.db = stack.enter_context(database(self.root/"active.sqlite"))
        self.inbox = stack.enter_context(database(self.root/"inbox.sqlite"))
        prepare(self.db)
        self.p = BoundedProducer(self.db, self.scope, 2)
        self.events = fixture(256)

    def put(self, *indices):
        for i in indices:
            self.p.push(self.events[i])
        self.p.flush()
        self.assertLessEqual(self.p.count(), 2)

    def send(self):
        return send_one(self.db, self.inbox, self.scope, TRADE)

    def test_limit_applies_to_first_packet_too(self):
        self.put(0, 1, 2, 3)
        self.assertEqual(self.p.bypassed, 2)
        self.assertEqual(self.send().ids(self.scope), (1, 2, 3, 4))

    def test_busy_bindings_and_unindexed_packet_survive_reopen(self):
        self.put(0, 1)
        head = pin(self.db, self.scope, TRADE)
        receive(self.inbox, self.scope, head)
        self.put(2, 3)
        self.assertEqual(list(self.db.execute("SELECT accepted_n FROM seen")), [(1,), (1,)])
        with database(self.root/"active.sqlite") as db:
            cold = BoundedProducer(db, self.scope, 2)
            for event in self.events[:4]:
                cold.push(event)
            cold.flush()
            self.assertEqual((cold.suppressed, cold.lookup_hits), (4, 2))
            self.assertEqual(cold.history, [])
        self.assertEqual(self.send(), head)
        self.assertEqual(self.send().number, 2)

    def test_active_unindexed_conflict_is_detected(self):
        self.put(0, 1)
        self.put(2)
        with self.assertRaisesRegex(ValueError, "conflicting"):
            self.p.push(replace(self.events[2], fact=self.events[3].fact))

    def test_stale_replay_after_eviction_credited_only_once(self):
        self.put(0, 1)
        self.send()
        self.put(2, 3)
        self.send()
        self.put(0, 1)
        self.send()
        self.assertEqual(self.inbox.execute("SELECT COUNT(*) FROM observations").fetchone(), (4,))
        self.assertEqual(self.inbox.execute("SELECT COUNT(*) FROM membership").fetchone(), (6,))

    def test_changed_old_event_denied_by_receiver_and_not_freed(self):
        self.put(0, 1)
        self.send()
        self.put(2, 3)
        self.send()
        self.p.push(replace(self.events[0], fact=self.events[1].fact))
        self.p.flush()
        with self.assertRaisesRegex(Reject, "observation_conflict"):
            self.send()
        self.assertEqual(pin(self.db, self.scope, TRADE), self.p.history[-1])
        self.assertEqual(self.inbox.execute("SELECT COUNT(*) FROM observations").fetchone(), (4,))

    def test_trim_failure_does_not_replace_a_packet(self):
        self.put(0, 1)
        self.send()
        self.db.execute("CREATE TRIGGER cut BEFORE DELETE ON seen BEGIN SELECT RAISE(ABORT,'cut'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            self.put(2)
        self.assertEqual(self.p.count(), 2)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM frames").fetchone(), (1,))
        self.db.execute("DROP TRIGGER cut")
        self.p.flush()
        self.assertEqual(self.send().number, 2)

    def test_smaller_budget_does_not_truncate_on_reopen(self):
        self.put(0, 1)
        for limit in (True, 0, -1, 1):
            with self.assertRaises(Reject):
                BoundedProducer(self.db, self.scope, limit)
        self.assertEqual(self.p.count(), 2)

    def test_bad_membership_or_binding_blocks_cold_start(self):
        self.put(0, 1)
        self.put(2)
        for change in ("UPDATE frames SET ids=X'5B5D' WHERE n=2",
                       "UPDATE seen SET accepted_n=2 WHERE seq='1'",
                       "UPDATE frames SET raw=X'AA' WHERE n=1"):
            self.db.execute(change)
            with self.assertRaises(Reject):
                BoundedProducer(self.db, self.scope, 2)
            self.db.rollback()
