"""BURST-02. Local synthetic records only, isolated throwaway SQLite files."""
from contextlib import ExitStack
from dataclasses import replace
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from burst import distort, fixture
from burst_restart import FAULTS, crash, run
from burst_store import acknowledge, audit, commit, database, deliver, pending, provision, unpack
from protocol_lab import Reject, encode


class RestartTests(unittest.TestCase):
    def test_same_last_packet_across_three_consecutive_failures(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            meta = provision(root, "repeat", 256, fixture(256))
            with database(root/"queue.sqlite") as db:
                initial = pending(db, meta)
            for stage in ("before", "after", "ack"):
                crash(root, meta, meta.count, stage)
                with database(root/"queue.sqlite") as queue, database(root/"inbox.sqlite") as inbox:
                    self.assertEqual(pending(queue, meta), initial[-1:])
                    audit(inbox, meta, initial[:-1] if stage == "before" else initial)
            with database(root/"queue.sqlite") as queue, database(root/"inbox.sqlite") as inbox:
                deliver(queue, inbox, meta, *initial[-1])
                self.assertEqual(pending(queue, meta), [])
                self.assertEqual(audit(inbox, meta, initial), fixture(256))

    def test_incomplete_receiver_and_lost_receipt(self):
        for fault in FAULTS:
            with self.subTest(fault=fault):
                r = run(256, "mixed", fault)
                self.assertEqual((r["unique"], r["peak"], r["net_cents"]), (241, 289, 5280))
                self.assertEqual((r["missing"], r["added"], r["missing_sl"]), (15, 8, 7))
                self.assertEqual(r["committed"], r["interrupted"]-int(fault=="before"))
                self.assertEqual(r["pending"], r["packets"]-r["interrupted"]+1)
                self.assertGreater(r["pending"], 1)

    def test_missing_tail_survives_history_and_restart(self):
        r = run(256, "clean", "ack", 128)
        self.assertEqual((r["peak"], r["missing"], r["net_cents"]), (128, 128, 5280))
        self.assertEqual(r["missing_sl"]+r["added"], 128)
        self.assertGreater(r["missing_sl"], 0)

    def test_missing_file_cannot_be_reseeded_on_resume(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"queue.sqlite"
            with self.assertRaises(sqlite3.OperationalError), database(path):
                self.fail("Opened a missing journal")
            self.assertFalse(path.exists())


class StoreTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(TemporaryDirectory()))
        arrivals = list(distort(fixture(256), "duplicate"))
        self.meta = provision(self.root, "fixture", 256, arrivals)
        self.queue = stack.enter_context(database(self.root/"queue.sqlite"))
        self.inbox = stack.enter_context(database(self.root/"inbox.sqlite"))
        self.initial = pending(self.queue, self.meta)
        self.first = self.initial[0]

    def test_wrong_ack_or_future_ack_cannot_skip_a_packet(self):
        next_packet = self.initial[1]
        answer = commit(self.inbox, self.meta, *next_packet)
        for packet in (self.first, next_packet):
            with self.assertRaises(Reject):
                acknowledge(self.queue, self.meta, *packet, answer)
        self.assertEqual(pending(self.queue, self.meta), self.initial)

    def test_stale_ack_does_not_remove_next_packet(self):
        answer = commit(self.inbox, self.meta, *self.first)
        acknowledge(self.queue, self.meta, *self.first, answer)
        with self.assertRaises(Reject):
            acknowledge(self.queue, self.meta, *self.first, answer)
        self.assertEqual(pending(self.queue, self.meta), self.initial[1:])

    def test_repeated_packet_preserves_one_copy_and_membership(self):
        a = commit(self.inbox, self.meta, *self.first)
        b = commit(self.inbox, self.meta, *self.first)
        self.assertEqual(a, b)
        self.assertEqual(len(audit(self.inbox, self.meta, [self.first])), 54)

    def test_conflicting_redelivery_rolls_back_whole_batch(self):
        deliver(self.queue, self.inbox, self.meta, *self.first)
        n, raw = self.initial[1]
        second = unpack(self.meta, n, raw)
        second["events"][-1]["fact"]["position"] += 1
        with self.assertRaisesRegex(Reject, "observation_conflict"):
            deliver(self.queue, self.inbox, self.meta, n, encode(second))
        audit(self.inbox, self.meta, [self.first])
        self.assertEqual(pending(self.queue, self.meta), self.initial[1:])

    def test_reused_packet_id_with_changed_body_is_not_acknowledged(self):
        commit(self.inbox, self.meta, *self.first)
        n, raw = self.first
        changed = unpack(self.meta, n, raw)
        changed["events"][0]["fact"]["position"] += 1
        with self.assertRaisesRegex(Reject, "packet_conflict"):
            deliver(self.queue, self.inbox, self.meta, n, encode(changed))
        self.assertEqual(pending(self.queue, self.meta), self.initial)
        audit(self.inbox, self.meta, [self.first])

    def test_wrong_session_body_and_last_boundary(self):
        with self.assertRaises(Reject):
            commit(self.inbox, replace(self.meta, session="other"), *self.first)
        with self.assertRaises(Reject):
            pending(self.queue, replace(self.meta, last=255))
        audit(self.inbox, self.meta, [])

    def test_receipt_hole_is_not_treated_as_progress(self):
        packet = self.initial[1]
        ack = commit(self.inbox, self.meta, *packet)
        with self.queue:
            self.queue.execute("UPDATE outbox SET ack=? WHERE n=2", (ack,))
        with self.assertRaisesRegex(Reject, "prefix"):
            pending(self.queue, self.meta)

    def test_removed_tail_and_changed_body_are_not_empty_success(self):
        for statement in ("DELETE FROM outbox WHERE n=(SELECT MAX(n) FROM outbox)",
                          "UPDATE outbox SET body=X'00' WHERE n=1"):
            self.queue.execute(statement)
            with self.assertRaisesRegex(Reject, "altered"):
                pending(self.queue, self.meta)
            self.queue.rollback()

    def test_inconsistent_receiver_detected_despite_ack(self):
        deliver(self.queue, self.inbox, self.meta, *self.first)
        with self.inbox:
            self.inbox.execute("DELETE FROM membership WHERE id='e1'")
        with self.assertRaisesRegex(Reject, "membership"):
            audit(self.inbox, self.meta, [self.first])
