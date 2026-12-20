"""BURST-08. Temporary databases only. Abrupt termination is confined to a child."""
from contextlib import ExitStack, closing
from dataclasses import replace
from multiprocessing import get_context, parent_process
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from burst import fixture
from burst_buffer import RESERVE, pin, receive, setup, usage
from burst_compact import bounds, initialize
from burst_dedup import prepare
from burst_gaps import GapProducer, prepare_archive, reclaim, reconcile
from burst_parallel import Scope, send_one
from burst_store import database
from delivery import SMALL, TRADE
from protocol_lab import Reject


def crash(path, scope, stage):
    if parent_process() is None:
        raise RuntimeError("child required")

    def cut(point):
        if stage == point:
            os._exit(81)

    class Interrupted(GapProducer):
        def register(self, db, frame, accepted):
            super().register(db, frame, accepted)
            if not accepted:
                cut("journaled")

    with database(path) as db:
        if stage in ("journaled", "issued"):
            writer = Interrupted(db, scope, 2)
            writer.push(fixture(256)[0])
            writer.flush()
            cut("issued")
        else:
            reclaim(db, scope, cut)


class GapTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        root = Path(stack.enter_context(TemporaryDirectory()))
        self.path = root/"active.sqlite"
        self.scope = Scope("gap-test", 256, 256)
        setup(root, self.scope, SMALL)
        self.db = stack.enter_context(database(self.path))
        self.inbox = stack.enter_context(database(root/"inbox.sqlite"))
        prepare(self.db)
        initialize(self.db, self.scope)
        prepare_archive(self.db, self.scope)
        self.events = fixture(256)
        self.writer = GapProducer(self.db, self.scope, 2)

    def cut(self, stage):
        child = get_context("spawn").Process(target=crash, args=(self.path, self.scope, stage))
        child.start()
        try:
            child.join(20)
            self.assertEqual(child.exitcode, 81)
        finally:
            if child.is_alive():
                child.terminate()
                child.join()
            child.close()
        self.writer = GapProducer(self.db, self.scope, 2)

    def capacity(self, size):
        with self.db:
            self.db.execute("UPDATE budget SET capacity=?", (size,))

    def put(self, *indices):
        for i in indices:
            self.writer.push(self.events[i])
        self.writer.flush()

    def send(self):
        return send_one(self.db, self.inbox, self.scope, TRADE)

    def status(self):
        return reconcile(self.db, self.inbox, self.scope)

    def refuse(self, *indices):
        used, _ = usage(self.db)
        self.capacity(RESERVE+used+1)
        self.put(*indices)
        self.capacity(SMALL)

    def evict(self):
        for i in (4, 5, 6):
            self.put(i)
            self.send()
        reclaim(self.db, self.scope)

    def test_refusal_commit_is_atomic_on_crash(self):
        self.capacity(RESERVE+1)
        for stage, count in (("journaled", 0), ("issued", 1)):
            self.cut(stage)
            self.assertEqual(bounds(self.db, self.scope), (0, count))
            for table in ("frames", "refusals", "refused_events", "seen"):
                self.assertEqual(self.db.execute(f"SELECT COUNT(*) FROM {table}").fetchone(), (count,))
            self.assertEqual(self.status()["missing"], {1} if count else set())

    def test_crash_reclaim_retains_gap_and_inflight_tail(self):
        self.refuse(0, 1)
        self.put(2)
        self.send()
        self.put(3)
        self.put(4)
        head = pin(self.db, self.scope, TRADE)
        receive(self.inbox, self.scope, head)
        for stage in ("deleted", "checkpoint", "committed"):
            self.cut(stage)
            self.assertEqual(bounds(self.db, self.scope), (2 if stage == "committed" else 0, 4))
            self.assertEqual(self.status()["missing"], {1, 2})
            self.assertEqual(pin(self.db, self.scope, TRADE), head)
        self.assertEqual(self.send(), head)
        self.assertEqual(self.send().number, 4)
        self.put(0)
        self.assertEqual(self.send().number, 5)
        self.assertEqual(self.status(), {"matched": {1}, "missing": {2}, "conflict": set()})

    def test_refusal_after_active_head_cannot_skip_it(self):
        self.put(4)
        self.refuse(0)
        self.assertEqual(reclaim(self.db, self.scope), 0)
        self.assertEqual(self.send().number, 1)
        self.evict()
        self.assertEqual(self.status()["missing"], {1})

    def test_duplicate_refusals_one_unresolved_event(self):
        self.refuse(0)
        self.refuse(0)
        self.evict()
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM refusals").fetchone(), (2,))
        self.assertEqual(self.status()["missing"], {1})
        self.put(0)
        self.assertEqual(self.status()["missing"], {1})
        self.send()
        self.assertEqual(self.status(), {"matched": {1}, "missing": set(), "conflict": set()})

    def test_changed_repeat_after_eviction_blocked(self):
        self.refuse(0)
        self.evict()
        self.writer = GapProducer(self.db, self.scope, 2)
        event = self.events[0]
        with self.assertRaisesRegex(ValueError, "conflicting observation"):
            self.writer.push(replace(event, fact=replace(event.fact, cents=12345)))
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM conflicts").fetchone(), (1,))
        self.assertEqual(self.status()["missing"], {1})

    def test_changed_receiver_data_is_not_recovery(self):
        self.refuse(0)
        self.put(0)
        self.send()
        with self.inbox:
            self.inbox.execute("UPDATE observations SET body=X'01'")
        self.assertEqual(self.status(), {"matched": set(), "missing": set(), "conflict": {1}})
        with self.inbox:
            self.inbox.execute("UPDATE observations SET session='other'")
        self.assertEqual(self.status()["missing"], {1})

    def test_damaged_journal_blocks_restart_reclamation_and_audit(self):
        self.refuse(0, 1)
        self.evict()
        self.refuse(2)
        for change in ("DELETE FROM refusals WHERE n=1", "DELETE FROM refused_events WHERE seq=1",
                       "DELETE FROM refusal_head", "UPDATE refused_events SET seq=8 WHERE seq=1",
                       "UPDATE frames SET ids=X'5B345D' WHERE state='overflow'",
                       "UPDATE refusals SET digest=zeroblob(32)"):
            with self.subTest(change=change), closing(sqlite3.connect(":memory:")) as altered:
                self.db.backup(altered)
                with altered:
                    altered.execute(change)
                with self.assertRaises(Reject):
                    GapProducer(altered, self.scope, 2)
                with self.assertRaises(Reject):
                    reclaim(altered, self.scope)
                with self.assertRaises(Reject):
                    reconcile(altered, self.inbox, self.scope)

    def test_journal_write_failure_preserves_previous_state(self):
        self.db.execute("""CREATE TRIGGER blocked BEFORE INSERT ON refused_events
                        BEGIN SELECT RAISE(ABORT,'cut'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            self.refuse(0)
        self.assertEqual(bounds(self.db, self.scope), (0, 0))
        self.assertEqual(self.status()["missing"], set())
        self.db.execute("DROP TRIGGER blocked")
        self.capacity(SMALL)
        self.writer.flush()
        self.assertEqual(self.send().number, 1)
