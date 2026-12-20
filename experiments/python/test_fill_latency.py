"""LAT-04. Synthetic market snapshots, no broker connection."""
from dataclasses import replace
from decimal import Decimal as D
import unittest

from fill_latency import freeze, freeze_order, reveal, summarize
from fill_latency_report import cases, controls, history, report, trace


class FillLatencyTests(unittest.TestCase):
    def setUp(self):
        self.data = {h.order.id: h for h in cases()}

    def test_blind_then_reveal_never_manufactures_sender_clock(self):
        frozen = freeze(cases())
        blind = reveal(frozen, [])
        self.assertTrue(all(r["call_ms"] is r["reply_ms"] is None for r in blind))
        opened = reveal(frozen, controls())
        self.assertEqual([(r["history"].first_ms, r["reply_ms"]) for r in opened[:2]],
                         [(1000, 1020), (5, 1025)])
        self.assertTrue(all(r["broker_cause"] is None and r["before_registration_ms"] is None
                            for r in opened))
        self.assertEqual(tuple(r["history"] for r in opened), frozen)

    def test_partial_execution_and_early_reply(self):
        row = report()["orders"][2]
        self.assertEqual((row["first_ms"], row["full_ms"], row["span_ms"], row["done_ms"]),
                         (20, 1020, 1000, 1021))
        self.assertEqual((row["call_ms"], row["reply_ms"]), (0.12, 40))
        self.assertEqual(row["active"], ("C1", "C2"))

    def test_cancelled_remainder_and_whole_cancellation(self):
        part, all_cancelled = (freeze_order(self.data[k]) for k in ("D", "F"))
        self.assertEqual((part.first_ms, part.full_ms, part.span_ms, part.done_ms), (20, None, 60, 140))
        self.assertEqual((all_cancelled.first_ms, all_cancelled.full_ms, all_cancelled.span_ms,
                          all_cancelled.done_ms), (None, None, None, 18))
        self.assertEqual(part.outcome, "cancelled")

    def test_retraction_replacement_and_stale_delivery(self):
        h = self.data["E"]
        f = freeze_order(h)
        self.assertEqual(f.active, ("E3", "E2"))
        self.assertEqual(f.withdrawn, ("E1",))
        self.assertEqual((f.first_ms, f.full_ms, f.span_ms), (45, 80, 35))
        self.assertEqual(f, freeze_order(replace(h, revisions=h.revisions*2)))
        without_replacement = freeze_order(replace(h, revisions=h.revisions[:3]))
        self.assertEqual(without_replacement.quality, "incomplete")
        self.assertIsNone(without_replacement.full_ms)
        self.assertIsNone(without_replacement.first_ms)

    def test_conflicting_versions_are_not_resolved_by_arrival_order(self):
        h = self.data["E"]
        last = replace(h.revisions[0], state="active")
        frozen = freeze_order(replace(h, revisions=h.revisions+(last,)))
        self.assertEqual(frozen.quality, "conflict")
        self.assertIsNone(frozen.first_ms)

    def test_coverage_before_first_and_after_first(self):
        h = self.data["G"]
        for limit, first in ((None, None), (2619, None), (2620, 20), (2625, 20)):
            row = freeze_order(replace(h, covered_until=limit))
            self.assertEqual(row.first_ms, first)
            self.assertIsNone(row.span_ms)
            self.assertIsNone(row.full_ms)
            self.assertEqual(row.done_ms, 90)

    def test_same_millisecond_is_not_missing(self):
        h = freeze_order(self.data["H"])
        self.assertEqual((h.first_ms, h.full_ms, h.span_ms), (0, 0, 0))
        single = freeze_order(self.data["A"])
        self.assertIsNone(single.span_ms)
        self.assertEqual(single.full_ms, single.first_ms)

    def test_negative_or_overfilled_excluded_from_all_aggregates(self):
        invalid = history("O", 10, 30, [("1", 1, "1.1")])
        frozen = freeze((self.data["I"], invalid, self.data["J"]))
        rows = reveal(frozen, [trace(k, "sync", 1, 2) for k in ("I", "O", "J")])
        self.assertEqual(summarize(rows, "sync")["n"], 0)
        self.assertEqual([x.quality for x in frozen], ["conflict", "not_market", "conflict"])

    def test_foreign_deal_or_clock_and_missing_volume(self):
        h = self.data["A"]
        original = h.revisions[0]
        for bad in (replace(original, clock="other"), replace(original, version=True),
                    replace(original, state="unknown"),
                    *(replace(original, deal=replace(original.deal, **change))
                      for change in (dict(account="other"), dict(order="B"), dict(position="P"),
                                     dict(side="SELL"), dict(ms=1012), dict(volume=D("NaN"))))):
            self.assertEqual(freeze_order(replace(h, revisions=(bad,))).quality, "conflict")
        self.assertEqual(freeze_order(replace(h, revisions=())).quality, "incomplete")

    def test_duplicate_order_or_shared_deal_rejected(self):
        h, other = self.data["A"], self.data["B"]
        with self.assertRaises(ValueError):
            freeze((h, h))
        d = other.revisions[0]
        foreign = replace(d, deal=replace(d.deal, id=h.revisions[0].deal.id))
        with self.assertRaises(ValueError):
            freeze((h, replace(other, revisions=(foreign,))))

    def test_ambiguous_request_foreign_session_and_invalid_sequence(self):
        frozen = freeze((self.data["A"],))
        r = controls()[0]
        for bad in ((r, r), (replace(r, mode="unknown"),), (controls()[1],),
                    (replace(r, session="other"),), (replace(r, request="other"),),
                    (replace(r, reply=replace(r.reply, us=r.returned.us-1)),)):
            with self.assertRaises(ValueError):
                reveal(frozen, bad)

    def test_unknown_precision_does_not_replace_measured_response(self):
        r = controls()[0]
        row = reveal(freeze((self.data["A"],)),
                     (replace(r, reply=replace(r.reply, uncertainty_us=None)),))[0]
        self.assertIsNone(row["reply_ms"])
        self.assertEqual(row["call_ms"], 1019)
        self.assertEqual(row["history"].first_ms, 1000)

    def test_mode_denominators(self):
        groups = report()["summary"]
        self.assertEqual(groups["sync"]["available"],
                         dict(first_ms=3, full_ms=2, span_ms=2, done_ms=4))
        self.assertEqual(groups["async"]["available"],
                         dict(first_ms=4, full_ms=3, span_ms=2, done_ms=4))
        self.assertEqual(groups["async"]["differences"]["reply_ms_full_ms"],
                         dict(n=3, median=980, low=19, high=1020))
