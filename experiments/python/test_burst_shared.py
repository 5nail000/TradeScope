"""BURST-10. Temporary sender, isolated child crashes, synthetic events."""
from contextlib import ExitStack, closing
from dataclasses import replace
from multiprocessing import get_context, parent_process
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from burst import fixture
from burst_buffer import RESERVE, setup
from burst_compact import bounds, compact, initialize
from burst_dedup import prepare
from burst_gaps import reconcile
from burst_parallel import Scope, send_one
from burst_shared import SharedProducer, archive
from burst_shared_report import compare
from burst_store import database
from delivery import SMALL, TRADE
from protocol_lab import Reject


def crash(path, scope, point, indices):
    if parent_process() is None:
        raise RuntimeError("child required")

    class Interrupted(SharedProducer):
        def record_refusal(self, db, frame, entries):
            super().record_refusal(db, frame, entries)
            if point == "before":
                os._exit(82)

    with database(path) as db:
        writer = Interrupted(db, scope, 2)
        events = fixture(256)
        for i in indices:
            writer.push(events[i])
        writer.flush()
        if point == "after":
            os._exit(82)


class SharedTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        root = Path(stack.enter_context(TemporaryDirectory()))
        self.path = root/"active.sqlite"
        self.scope = Scope("same-block", 256, 256)
        setup(root, self.scope, RESERVE+1)
        self.db = stack.enter_context(database(self.path))
        self.inbox = stack.enter_context(database(root/"inbox.sqlite"))
        prepare(self.db)
        initialize(self.db, self.scope)
        SharedProducer.prepare(self.db, self.scope)
        self.writer = SharedProducer(self.db, self.scope, 2)
        self.events = fixture(256)

    def put(self, *indices):
        for i in indices:
            self.writer.push(self.events[i])
        self.writer.flush()

    def status(self):
        return reconcile(self.db, self.inbox, self.scope, reader=archive)

    def cut(self, point, indices):
        child = get_context("spawn").Process(target=crash, args=(self.path, self.scope, point, indices))
        child.start()
        try:
            child.join(20)
            self.assertEqual(child.exitcode, 82)
        finally:
            if child.is_alive():
                child.terminate()
                child.join()
            child.close()
        self.writer = SharedProducer(self.db, self.scope, 2)

    def test_partial_overlap_and_order_are_distinct(self):
        for indices in ((0, 1), (1, 0), (1, 2), (0, 1), (0,), (1, 0)):
            self.put(*indices)
        self.assertEqual(self.db.execute("SELECT n,block FROM refusals ORDER BY n").fetchall(),
                         [(1, 1), (2, 2), (3, 3), (4, 1), (5, 5), (6, 2)])
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM refused_events").fetchone(), (7,))
        self.assertEqual(compact(self.db, self.scope, archive=archive), 5)
        self.assertEqual(self.status()["missing"], {1, 2, 3})
        self.writer = SharedProducer(self.db, self.scope, 2)
        with self.db:
            self.db.execute("UPDATE budget SET capacity=?", (SMALL,))
        self.put(1)
        self.assertEqual(send_one(self.db, self.inbox, self.scope, TRADE).number, 7)
        self.assertEqual(self.status(), {"matched": {2}, "missing": {1, 3}, "conflict": set()})

    def test_changed_event_cannot_reuse_block_after_eviction(self):
        self.put(0, 1)
        self.put(0, 1)
        self.put(2, 3)
        compact(self.db, self.scope, archive=archive)
        self.writer = SharedProducer(self.db, self.scope, 2)
        event = self.events[0]
        with self.assertRaisesRegex(ValueError, "conflicting observation"):
            self.writer.push(replace(event, fact=replace(event.fact, cents=12345)))
        self.assertEqual(bounds(self.db, self.scope), (2, 3))
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM conflicts").fetchone(), (1,))
        self.assertEqual(self.status()["missing"], {1, 2, 3, 4})

    def test_corruption_after_compaction_fails_closed(self):
        self.put(0, 1)
        self.put(2, 3)
        self.put(0, 1)
        self.put(2, 3)
        compact(self.db, self.scope, archive=archive)
        for change in ("DELETE FROM refused_events WHERE n=1 AND ordinal=1",
                       "UPDATE refused_events SET digest=zeroblob(32) WHERE n=1 AND ordinal=0",
                       "UPDATE refusals SET fingerprint=NULL WHERE n=1",
                       "UPDATE refusals SET block=2 WHERE n=3",
                       "UPDATE refusals SET block=3 WHERE n=4",
                       "UPDATE refusals SET digest=zeroblob(32) WHERE n=3",
                       "DELETE FROM refusals WHERE n=3",
                       "INSERT INTO refused_events VALUES(3,0,1,zeroblob(32))"):
            with self.subTest(change=change), closing(sqlite3.connect(":memory:")) as altered:
                self.db.backup(altered)
                with altered:
                    altered.execute(change)
                with self.assertRaises(Reject):
                    SharedProducer(altered, self.scope, 2)
                with self.assertRaises(Reject):
                    compact(altered, self.scope, archive=archive)
                with self.assertRaises(Reject):
                    reconcile(altered, self.inbox, self.scope, reader=archive)

    def test_crash_when_creating_block_or_reference(self):
        for before in (0, 1):
            for point in ("before", "after"):
                self.cut(point, (0, 1))
                count = before + int(point == "after")
                self.assertEqual(bounds(self.db, self.scope), (0, count))
                self.assertEqual(self.db.execute("SELECT COUNT(*) FROM refusals").fetchone(), (count,))
                self.assertEqual(self.db.execute("SELECT COUNT(*) FROM refused_events").fetchone(),
                                 (2 if count else 0,))
                self.assertEqual(self.status()["missing"], {1, 2} if count else set())
        self.assertEqual(self.db.execute("SELECT block FROM refusals ORDER BY n").fetchall(), [(1,), (1,)])

    def test_pair_retains_all_attempts(self):
        for pool in (1, 2, 4):
            rows = compare(4, pool, repeats=2)
            self.assertEqual([x["missing"] for x in rows], [64*pool, 64*pool, 0, 0])
            self.assertTrue(all(x["refusals"] == 4 for x in rows))

    def test_invalid_load_rejected(self):
        for count, pool in ((0, 1), (2, 3), (2, 0), (512, True), (513, 1)):
            with self.assertRaises(ValueError):
                compare(count, pool)
