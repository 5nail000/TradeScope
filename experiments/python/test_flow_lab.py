"""Cross-layer checks on synthetic references and independent history."""
from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from flow_lab import (ACCOUNT, BASE, CORRECTED, export, opened, packet, reconcile, replay, run)
from protocol_lab import Principal, Reject, encode


class FlowTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        connection = opened(Path(temp.name))
        self.box, self.store, self.history = connection.__enter__()
        self.addCleanup(connection.__exit__, None, None, None)
        self.send(packet())

    def send(self, obj):
        return self.box.commit(Principal(obj["account"], obj["agent"]), encode(obj))

    def apply(self, rows=BASE, job="base", complete=True):
        return reconcile(self.box, self.store, self.history, job, rows, complete=complete)[1]

    def test_loss_crash_restore(self):
        trace = {step["step"]: step for step in run()}
        self.assertEqual([trace[k]["observations"] for k in ("lost_reply","retry","two_sources")], [2,2,4])
        self.assertEqual(trace["two_sources"]["operations"], 2)
        self.assertIsNone(trace["two_sources"]["cents"])
        self.assertEqual(trace["gap"]["quality"], "partial")
        self.assertEqual(trace["base"]["cents"], 1200)
        for k in ("rollback","restored_base"):
            self.assertEqual(trace[k]["report"], trace["base"]["report"])
            self.assertEqual(trace[k]["quality"], "stale")
            self.assertIsNone(trace[k]["cents"])
        for k in ("corrected","repeat","recovered"):
            self.assertEqual(trace[k]["cents"], 900)
            self.assertEqual(trace[k]["report"], trace["corrected"]["report"])
        self.assertNotEqual(trace["base"]["report"], trace["corrected"]["report"])

    def test_missing_page_and_stale_export(self):
        with self.assertRaises(ValueError):
            export(self.apply((), complete=False), BASE)
        previous = self.apply()
        same_total = (BASE[0], replace(CORRECTED[1], cents=BASE[1].cents))
        for checkpoint in (None, (), CORRECTED, same_total):
            with self.assertRaises(ValueError):
                export(previous, checkpoint)
        fresh = self.apply(CORRECTED, "fix")
        self.assertEqual(json.loads(export(fresh, CORRECTED)),
                         dict(synthetic=True, operations=2, cents=900, currency="USD"))
        self.assertEqual(self.apply(), fresh)

    def test_missing_or_unrelated_rows(self):
        for rows in (BASE[:1], BASE + BASE[:1], (BASE[0], replace(BASE[1], position="other"))):
            with self.assertRaisesRegex(ValueError, "disagree"):
                self.apply(rows)
        self.assertEqual(self.history.checkpoint(ACCOUNT, "base"), (0,0))

    def test_disagreeing_observers_stay_blocked(self):
        second = packet("B")
        second["events"][0]["payload"]["order"] = "212"
        self.send(second)
        for _ in range(2):
            with self.assertRaisesRegex(ValueError, "conflict"):
                self.apply()

    def test_distinct_accounts_same_ids_and_high_bit(self):
        # Both sequence numbers have the same low 63 bits.
        for account in (ACCOUNT, "second"):
            obj = packet(account=account)
            obj["packet"] = "more"
            obj["events"] = [dict(obj["events"][1], id="extra", seq=str(2**63 - 1))]
            if account != ACCOUNT:
                self.send(packet(account=account))
            self.send(obj)
            snapshot = replay(self.box, self.store, account)
            self.assertEqual(snapshot["observed_deals"], 3)
            self.assertEqual(snapshot["operations"], 2)
        self.assertEqual(self.apply()["cents"], 1200)

    def test_repack_and_decimal_equivalence(self):
        obj = packet()
        obj["packet"] = "repacked"
        self.send(obj)
        other = packet("B")
        other["events"][0]["payload"]["lots"] = "0.1"
        self.send(other)
        self.assertEqual(self.apply()["cents"], 1200)
        self.assertEqual(self.store.snapshot(ACCOUNT)["observed_deals"], 4)

    def test_wire_cannot_set_money(self):
        obj = packet("B")
        obj["events"][1]["payload"]["cents"] = 100000
        with self.assertRaises(Reject):
            self.send(obj)
        self.assertEqual(self.apply()["cents"], 1200)
        self.assertEqual(self.store.snapshot(ACCOUNT)["observed_deals"], 2)


if __name__ == "__main__":
    unittest.main()
