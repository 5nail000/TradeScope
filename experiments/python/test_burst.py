import unittest

from burst import Conflict, Fact, Ledger, MODES, Observation, distort, fixture, replay


class SyntheticMatrix(unittest.TestCase):
    def test_injections_use_original_numbers(self):
        source = fixture(256)
        ids = [e.seq for e in distort(source, "swap")]
        self.assertEqual(ids[:4], [1, 3, 2, 4])
        self.assertEqual(ids[-6:], list(range(251, 257)))
        combined = [e.seq for e in distort(source, "mixed")]
        self.assertEqual(combined[:6], [1, 3, 2, 4, 5, 5])
        self.assertEqual(combined.count(85), 0)
        self.assertNotIn(17, combined)
        self.assertEqual(source[16].fact.kind, "sl")
        self.assertEqual(source[17].fact.position, source[16].fact.position)

    def test_all_sizes_and_modes(self):
        # Size, missing SL, expected total in cents, clean duplicates, surviving duplicates.
        for n, stops, total, dup, mixed in [(256, 7, 5280, 51, 48),
                                            (1024, 31, 21120, 204, 192),
                                            (2048, 60, 42240, 409, 385)]:
            for mode in MODES:
                with self.subTest(n=n, mode=mode):
                    data = replay(n, mode, repeats=1)
                    gaps = list(range(17, n+1, 17)) if mode in ("drop", "mixed") else []
                    self.assertEqual(data["missing_ids"], gaps)
                    self.assertEqual(data["stream_complete"], not gaps)
                    self.assertEqual(data["duplicates"], {"duplicate": dup, "mixed": mixed}.get(mode, 0))
                    self.assertEqual(data["missing_sl"], stops if gaps else 0)
                    self.assertEqual(sum(data["added"].values()) + data["missing_sl"], len(gaps))
                    self.assertEqual(data["links_after"], n//4)
                    self.assertEqual(data["net_cents"], total)
                    self.assertEqual(data["peak"], n-len(gaps)+data["duplicates"])

    def test_bounded_queue_and_known_tail(self):
        clean = replay(2048, "clean", capacity=1024, repeats=1)
        self.assertEqual(clean["missing_ids"], list(range(1025, 2049)))
        self.assertEqual(clean["queue_rejected"], 1024)
        self.assertEqual(clean["missing_sl"], 342)
        self.assertEqual(clean["net_cents"], 42240)
        mixed = replay(2048, "mixed", capacity=2048, repeats=1)
        self.assertEqual(mixed["queue_rejected"], 265)
        self.assertEqual(mixed["rejected_unique"], 221)
        self.assertEqual(mixed["omitted"], 120)
        self.assertEqual(mixed["net_cents"], 42240)
        # Capacity ends between a unique message and its retransmission.
        cut = replay(256, "duplicate", capacity=5, repeats=1)
        self.assertNotIn(5, cut["missing_ids"])


class LedgerChecks(unittest.TestCase):
    def test_two_agents_deal_before_order_and_two_accounts(self):
        fill = Fact("close_fill", 11, 12, 13, 2000)
        order = Fact("close_order", 11, 12)
        a = Ledger("A")
        for session in ("agent1", "agent2"):
            a.observe("A", session, Observation(1, fill))
            a.observe("A", session, Observation(1, fill))
        self.assertEqual(a.balance(), (0, {11: 2000}))
        self.assertEqual(a.reconcile("A", [fill, order]), {"close_order": 1})
        self.assertEqual(a.balance(), (1, {11: 2000}))
        b = Ledger("B")
        other = Fact("close_fill", 11, 12, 13, -1500)
        b.reconcile("B", [order, other])
        self.assertEqual(b.balance(), (1, {11: -1500}))
        with self.assertRaises(ValueError):
            a.reconcile("B", [other])
        self.assertEqual(a.balance(), (1, {11: 2000}))
        self.assertEqual(len(a.streams), 2)

    def test_late_event_and_history_have_different_coverage(self):
        ledger = Ledger("A")
        order, fill, stop, later = fixture(256)[:4]
        for event in (later, fill):
            ledger.observe("A", "A1", event)
        ledger.reconcile("A", [order.fact, fill.fact])
        self.assertEqual(ledger.ordered("A1", 4), [None, fill.fact, None, later.fact])
        ledger.observe("A", "A1", stop)
        self.assertEqual(ledger.ordered("A1", 4)[2], stop.fact)
        self.assertIsNone(ledger.ordered("A1", 4)[0])
        with self.assertRaises(ValueError):
            ledger.ordered("A1", 3)
        with self.assertRaises(ValueError):
            ledger.reconcile("A", [stop.fact])

    def test_conflicting_versions_block_total(self):
        for same_sequence in (True, False):
            ledger = Ledger("A")
            ledger.observe("A", "A1", Observation(1, Fact("open_fill", 1, 2, 3, -5)))
            with self.assertRaises(Conflict):
                ledger.observe("A", "A1", Observation(1 if same_sequence else 2,
                                                        Fact("open_fill", 1, 2, 3, -7)))
            with self.assertRaises(Conflict):
                ledger.balance()
            self.assertEqual(ledger.ordered("A1", 1)[0].cents, -5)

    def test_wrong_position_cannot_link(self):
        ledger = Ledger("A")
        ledger.reconcile("A", [Fact("close_order", 90, 2), Fact("close_fill", 91, 2, 3, 5)])
        with self.assertRaises(Conflict):
            ledger.balance()
