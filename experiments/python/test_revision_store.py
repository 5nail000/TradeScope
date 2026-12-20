import json
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from revision_cases import A, B, FIX, ORDER, synthetic
from revision_store import Store


class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.db = Store(":memory:")
        self.addCleanup(self.db.close)

    def test_orders_before_or_after_and_restart(self):
        with TemporaryDirectory() as root:
            a = synthetic(Path(root)/"a")
            b = synthetic(Path(root)/"b", True)
        self.assertEqual(a["before"]["observed_deals"], 0)
        self.assertEqual(a["after"]["unresolved"], 1)
        self.assertEqual(b["after"]["unresolved"], 0)
        self.assertEqual(a["linked"], b["linked"])
        self.assertEqual(a["linked"], dict(observed_deals=2, operations=1, unresolved=0,
                                          conflicts=0, versions=2, cents=2000))
        self.assertEqual(a["restart"]["observed_deals"], 3)
        self.assertEqual(a["restart"]["cents"], 2000)
        self.assertEqual(a["other"]["cents"], 900)
        self.assertIsNone(a["disputed"]["cents"])
        self.assertEqual(a["corrected"]["cents"], 1800)
        self.assertEqual((a["schema"], a["recovered"]), ("schema", "ack"))

    def test_revision_survives_old_delivery(self):
        self.db.ingest("a", [A])
        self.assertEqual(self.db.ingest("h", [FIX]), "unverified_revision")
        with self.assertRaises(InterruptedError):
            self.db.ingest("h", [A, FIX], confirmed=True, fail="before")
        self.assertEqual(self.db.snapshot("lab")["cents"], 2000)
        self.db.ingest("h", [A, FIX], confirmed=True)
        self.db.ingest("b", [B])
        self.assertEqual(self.db.snapshot("lab")["cents"], 1800)
        values = [json.loads(p)[1] for p, in self.db.db.execute("SELECT payload FROM versions ORDER BY revision")]
        self.assertEqual(values, [2000, 1800])

    def test_cancel_and_separate_adjustment(self):
        self.db.ingest("a", [A, ORDER])
        cancel = replace(FIX, state="cancelled", cents=0)
        cash = replace(FIX, kind="adjustment", uid="h2", seq=2, ticket="2", lots="", revision=0, cents=-75)
        for packet in ("c", "repeat"):
            self.assertEqual(self.db.ingest(packet, [cancel, cash], confirmed=True), "ack")
            snap = self.db.snapshot("lab")
            self.assertEqual((snap["operations"], snap["cents"], snap["unresolved"]), (1, -75, 0))

    def test_tombstone(self):
        self.db.ingest("a", [A])
        self.db.ingest("remove", [replace(FIX, state="deleted", cents=0)], confirmed=True)
        self.db.ingest("b", [B])
        snap = self.db.snapshot("lab")
        self.assertEqual((snap["cents"], snap["versions"]), (0, 2))

    def test_disputed_payload_rolls_back_whole_batch(self):
        self.db.ingest("a", [A])
        for item in (replace(A, uid="different"), replace(B, cents=100), replace(A, cents=100)):
            self.assertEqual(self.db.ingest("bad", [ORDER, item]), "conflict")
        disputed = self.db.snapshot("lab")
        self.assertEqual(disputed["versions"], 1)
        self.assertIsNone(disputed["cents"])
        self.assertEqual(self.db.ingest("ok", [ORDER, FIX], confirmed=True), "ack")
        self.assertEqual(self.db.snapshot("lab")["conflicts"], 0)

    def test_gap_is_atomic(self):
        self.assertEqual(self.db.ingest("gap", [A, replace(FIX, revision=2)], confirmed=True), "revision_gap")
        self.assertEqual(self.db.snapshot("lab")["observed_deals"], 0)

    def test_volume_and_packet_validation(self):
        for v in ("0", "-1", "NaN", "bad", "Infinity"):
            self.assertEqual(self.db.ingest("p", [ORDER, replace(A, lots=v)]), "volume")
        self.assertEqual(self.db.snapshot("lab")["versions"], 0)
        self.assertEqual(self.db.ingest("p", [A]), "ack")
        self.assertEqual(self.db.ingest("p", [B]), "packet_conflict")
        self.assertEqual(self.db.ingest("next", [B]), "ack")

    def test_missing_amount_and_zero_are_distinct(self):
        self.db.ingest("a", [replace(A, cents=None)])
        self.assertIsNone(self.db.snapshot("lab")["cents"])
        self.db.ingest("h", [replace(FIX, cents=0)], confirmed=True)
        self.assertEqual(self.db.snapshot("lab")["cents"], 0)


if __name__ == "__main__":
    unittest.main()
