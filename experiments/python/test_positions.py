"""POC-008 independent oracles. Only synthetic trades."""
from dataclasses import replace
from decimal import Decimal as D
import unittest

from position_cases import ACCOUNT, B, S, events, hedge_case, partial_case, report, snapshots
from position_replay import Book, deviation, execution, transitions


class ExecutionTests(unittest.TestCase):
    def test_one_second_before_first_vs_between_fills(self):
        a = partial_case(initial_delay=1000)
        b = partial_case(tail_delay=1000)
        self.assertEqual((a["first_ms"], a["full_ms"], a["span_ms"]), (1020, 1080, 60))
        self.assertEqual((b["first_ms"], b["full_ms"], b["span_ms"]), (20, 1080, 1060))
        self.assertEqual(a["vwap"], b["vwap"])

    def test_fill_times_are_separate_from_done(self):
        r = partial_case(reverse=True)
        self.assertEqual(r, partial_case())
        self.assertEqual((r["first_ms"], r["full_ms"], r["span_ms"], r["done_ms"]), (20, 80, 60, 90))
        self.assertEqual((r["vwap"], r["spread"], r["adverse"]), (D("100.06"), D(".02"), D(".06")))

    def test_cancel_after_partial(self):
        r = partial_case(cancel=True)
        self.assertEqual((r["executed"], r["cancelled"], r["unaccounted"]), (D(".4"), D(".6"), 0))
        self.assertEqual((r["vwap"], r["first_ms"], r["full_ms"], r["span_ms"]), (100, 20, None, None))

    def test_missing_fill_is_not_cancellation(self):
        o, d = events()[0:2]
        for order in (o, replace(o, status="cancelled", cancelled_volume=D(".2"))):
            fill = replace(d, volume=D(".4"))
            r = execution(order, [fill])
            self.assertEqual(r["unaccounted"], D(".6") - order.cancelled_volume)
            self.assertEqual((r["vwap"], r["first_ms"], r["full_ms"]), (None, None, None))
            self.assertEqual(len(r["fills"]), 1)
            with self.assertRaises(ValueError):
                Book(ACCOUNT, [order, fill])
        with self.assertRaises(ValueError):
            execution(replace(o, status="cancelled"), [])

    def test_only_confirmed_quotes_and_references(self):
        o, d = events()[0:2]
        r = execution(o, [d, d], quote=(None, D(100)))
        self.assertEqual((r["vwap"], r["spread"], r["adverse"]), (100, None, None))
        self.assertIsNone(deviation("SELL", D(100), None))
        with self.assertRaises(ValueError):
            execution(o, [d, replace(d, price=D("101"))])

    def test_independent_examples(self):
        r = report()["independent_examples"]
        self.assertEqual((r["sell_adverse"], r["posted_net"]), (D(".10"), D("20.50")))
        self.assertEqual(tuple(r["buy_points"]), (25, 40))
        self.assertIsNone(r["buy_with_gap"]["full"])


class PositionTests(unittest.TestCase):
    def test_other_expert_and_ticket_change(self):
        r = hedge_case(None, reverse=True)
        b, s = (r["positions"][key] for key in (B, S))
        self.assertEqual((b["side"], s["side"], b["author"], s["author"]), ("BUY", "SELL", 42, 42))
        self.assertEqual([x["magic"] for x in b["deals"]], [42, 77])
        self.assertEqual((b["remaining"], b["realized"], s["remaining"]), (D(".6"), 24, 1))
        self.assertEqual(r["changes"][-1]["endpoint_changes"], {"ticket": ("B1", "B2")})

    def test_independent_exit_does_not_close_the_other_side(self):
        feed = events(None)
        order, deal = feed[-2:]
        feed.extend([replace(order, id="OY", setup_ms=810, done_ms=830, volume=D(".6")),
                     replace(deal, order="OY", id="DY", ms=820, volume=D(".6"), profit=D(36))])
        p = Book(ACCOUNT, feed).at(830)
        self.assertEqual((p[B].volume, p[B].realized, p[S].volume, p[S].realized), (0, 60, 1, 0))

    def test_conversion_is_not_assumed(self):
        r = hedge_case()
        b, s = (r["partial_marks"][key] for key in (B, S))
        self.assertEqual((b["floating"], s["floating"]), (30, -12))
        self.assertEqual(r["missing_conversion"], dict(b, floating=None))

    def test_both_close_by_directions_and_duplicate_delivery(self):
        for primary, other in [(B, S), (S, B)]:
            feed = events(primary)
            book = Book(ACCOUNT, list(reversed(feed)) + feed)
            self.assertNotIn("OC", book.history(other, both_links=False)["orders"])
            for key in (primary, other):
                self.assertIn("OC", book.history(key)["orders"])
                self.assertIn("DC-"+key, book.history(key, both_links=False)["deals"])
            p = book.at(910)
            self.assertEqual((p[B].volume, p[S].volume), (0, D(".4")))
            self.assertEqual((p[primary].deals[-1].cash, p[other].deals[-1].cash), (24, 0))
            self.assertEqual(p[B].realized + p[S].realized, 48)
            self.assertEqual(hedge_case(primary)["realized_total"], 48)

    def test_corrupt_inputs(self):
        f = events()
        for bad in [f[:-1], f[1:], f + [replace(f[1], magic=3)], f + [replace(f[1], account="other")],
                    f[:-1] + [replace(f[-1], volume=D(".5"))],
                    f[:-3] + [replace(f[-3], position_by=B)] + f[-2:]]:
            with self.subTest(bad=bad[-1].id), self.assertRaises(ValueError):
                Book(ACCOUNT, bad)
        with self.assertRaises(ValueError):
            Book(ACCOUNT, f[:4] + [replace(x, volume=D("1.1")) for x in f[4:6]]).at(710)

    def test_distinct_level_and_volume_observations(self):
        changes = hedge_case(None)["changes"]
        self.assertEqual([list(c["endpoint_changes"]) for c in changes],
                         [["sl"], ["sl"], ["sl"], ["tp"], ["volume"], ["ticket"]])
        self.assertEqual([c["volume_update_ms"] for c in changes], [100]*4 + [700, 700])
        self.assertEqual([c["notice_ms"] for c in changes[:4]], [307, 407, 507, 607])
        self.assertTrue(all(c["stop_effective_ms"] is None for c in changes))
        with self.assertRaises(ValueError):
            transitions(snapshots()[0]["B1"], snapshots()[1]["S1"])

    def test_missing_snapshot_does_not_create_stop_history(self):
        r = hedge_case(gap=True)
        self.assertNotIn(410, [x["ms"] for x in r["snapshot_history"]])
        gaps = {c["position"]: c for c in r["changes"] if c["coverage"] == "gap"}
        self.assertEqual(gaps[B]["observation_window_ms"], (310, 510))
        self.assertEqual(gaps[B]["endpoint_changes"], {"sl": (D("99.20"), D("99.60"))})
        self.assertEqual(gaps[S]["endpoint_changes"], {})
        self.assertIsNone(gaps[B]["stop_effective_ms"])


if __name__ == "__main__":
    unittest.main()
