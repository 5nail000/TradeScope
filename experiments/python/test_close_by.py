"""Synthetic Close By checks for AUD-013."""
from dataclasses import replace
from decimal import Decimal as D
from itertools import permutations
import unittest

from close_by_cases import ACCOUNT, B, S, OWNERS, sample, summary
from position_cases import events
from position_replay import Book, close_by_view


class CloseByTests(unittest.TestCase):
    def setUp(self):
        opening, self.order, self.rows = sample()
        self.before = Book(ACCOUNT, opening).at(899)

    def view(self, rows, owners=OWNERS):
        return close_by_view(self.order, rows, self.before, owners)

    def test_matrix(self):
        cases = list(summary())
        self.assertEqual(len(cases), 24)
        for case in cases:
            a, b = case["legs"][B], case["legs"][S]
            self.assertEqual((a["owner"], b["owner"]), ("Alpha", "Beta"))
            self.assertEqual(case["attribution"], "order_dependent")
            self.assertFalse(case["owner_total_comparable"])
            self.assertFalse(case["position_comparable"])
            if case["stage"] == "late":
                self.assertEqual(case["status"], "pending")
                self.assertIsNone(b["observed_cash"])
                for key in ("remaining", "posted_lifetime", "outcome"):
                    self.assertIsNone(a[key])
                    self.assertIsNone(b[key])
                self.assertIsNone(case["pair_net"])
                self.assertIsNone(case["matched_volume"])
                continue
            self.assertEqual(case["status"], "matched")
            equal = case["buy"] == case["sell"]
            total = 200 if equal else 120
            self.assertEqual(case["pair_net"], total)
            self.assertEqual(case["matched_volume"], 1 if equal else D(".6"))
            self.assertEqual((a["observed_cash"], b["observed_cash"]),
                             (total, 0) if case["primary"] == B else (0, total))
            for key, leg in ((B,a),(S,b)):
                left = D(".4") if not equal and case["buy" if key == B else "sell"] == "1" else 0
                self.assertEqual(leg["remaining"], left)
                self.assertEqual(leg["outcome"], "open" if left else
                                 "profit" if case["primary"] == key else "flat")

    def test_split_permutations_and_two_observers(self):
        for main in (B, S):
            opening, order, rows = sample(main, "1", ".6", True)
            before = Book(ACCOUNT, opening).at(899)
            baseline = close_by_view(order, rows, before, OWNERS)
            for delivery in permutations(rows):
                feed = list(delivery)*2
                self.assertEqual(close_by_view(order, feed, before, OWNERS), baseline)
                final = Book(ACCOUNT, opening+[order]+feed).at(910)
                self.assertEqual((final[B].volume, final[S].volume), (D(".4"), 0))
                self.assertEqual(final[B].realized + final[S].realized, 120)
            self.assertEqual(before[B].volume, 1)

    def test_only_one_partial_fill_missing(self):
        opening, order, rows = sample(split=True)
        view = close_by_view(order, rows[::2], Book(ACCOUNT, opening).at(899), OWNERS)
        self.assertEqual(view["legs"][B]["missing_volume"], D(".6"))
        self.assertEqual(view["observed_cash"], 80)
        self.assertIsNone(view["pair_net"])
        with self.assertRaises(ValueError):
            Book(ACCOUNT, opening+[order]+rows[::2])

    def test_strict_cut_inside_offset_cannot_claim_final_outcome(self):
        opening, order, rows = sample(split=True)
        book = Book(ACCOUNT, opening+[order]+rows)
        with self.assertRaisesRegex(ValueError, "partial Close By"):
            book.at(900)
        self.assertEqual(book.at(899)[B].volume, 1)
        self.assertEqual(book.at(901)[B].volume, 0)

    def test_both_legs_fragmented_and_same_ms_across_positions(self):
        opening, order, rows = sample(S, split=True)
        peer = rows.pop()
        rows.extend([replace(peer, id=f"p{i}", volume=D(".5"), profit=D(100), ms=900+i)
                     for i in range(2)])
        before = Book(ACCOUNT, opening).at(899)
        for delivery in permutations(rows):
            view = close_by_view(order, delivery, before, OWNERS)
            self.assertEqual((view["status"], view["pair_net"]), ("matched", 200))
            self.assertEqual(view["legs"][S]["posted_lifetime"], 200)

    def test_zero_is_distinct_from_absent(self):
        self.assertIsNone(self.view([])["observed_cash"])
        self.assertEqual(self.view(self.rows[1:])["observed_cash"], 0)
        self.assertEqual(self.view(self.rows[:1])["observed_cash"], 200)
        for rows in ([], self.rows[1:], self.rows[:1]):
            self.assertIsNone(self.view(rows)["pair_net"])

    def test_commission_swap_fee_are_signed_and_separate(self):
        a,b = self.rows
        view = self.view([replace(a, commission=D("-1.25"), swap=D(".5")),
                          replace(b, fee=D("-.25"))])
        self.assertEqual(view["pair_net"], 199)
        self.assertEqual(view["legs"][S]["outcome"], "loss")
        self.assertEqual(view["legs"][B]["posted_lifetime"], D("199.25"))

    def test_previous_exit_not_added_to_pair(self):
        source = events(S)
        before = Book(ACCOUNT, source[:-3]).at(899)
        view = close_by_view(source[-3], source[-2:], before, OWNERS)
        self.assertEqual(view["pair_net"], 24)
        self.assertEqual(sum(v["posted_lifetime"] for v in view["legs"].values()), 48)
        self.assertEqual(view["legs"][S]["outcome"], "open")

    def test_negative_and_zero(self):
        for price, expected in (("100",0), ("98",-200)):
            opening, order, rows = sample(S, sell_price=price)
            result = close_by_view(order, rows, Book(ACCOUNT, opening).at(899), OWNERS)
            self.assertEqual(result["pair_net"], expected)
            self.assertEqual(result["legs"][S]["outcome"], "loss" if expected else "flat")

    def test_owner_scope(self):
        same = {B:"Alpha", S:"Alpha"}
        self.assertTrue(self.view(self.rows, same)["owner_total_comparable"])
        self.assertFalse(self.view(self.rows, same)["position_comparable"])
        self.assertFalse(self.view(self.rows[:1], same)["owner_total_comparable"])
        unknown = self.view(self.rows, {B:"Alpha"})
        self.assertEqual(unknown["attribution"], "unknown")
        self.assertFalse(unknown["owner_total_comparable"])
        self.assertEqual(unknown["pair_net"], 200)

    def test_unexpected_peer_profit_needs_review(self):
        a,b = self.rows
        result = self.view([a,replace(b, profit=D(200))])
        self.assertEqual((result["status"], result["observed_cash"]), ("review",400))
        self.assertIsNone(result["pair_net"])

    def test_ambiguous_time(self):
        opening, order, rows = sample(split=True)
        rows[1] = replace(rows[1], ms=900)
        view = close_by_view(order, rows, Book(ACCOUNT, opening).at(899), OWNERS)
        self.assertEqual(view["status"], "ambiguous_order")
        self.assertIsNone(view["pair_net"])

    def test_invalid_facts(self):
        a,b = self.rows
        for changes in ({"account":"other"}, {"position":"wrong"}, {"id":a.id},
                        {"side":"SELL"}, {"ms":912}, {"entry":"out"}, {"order":"else"},
                        {"volume":D(2)}, {"volume":D(0)}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.view([a,replace(b, **changes)])
        with self.assertRaises(ValueError):
            self.view([a,b,replace(a, profit=D(201))])

    def test_check_pre_offset_cut(self):
        with self.assertRaises(ValueError):
            close_by_view(replace(self.order, volume=D(".5")), [], self.before, OWNERS)
        with self.assertRaises(ValueError):
            close_by_view(self.order, self.rows, {B:self.before[B]}, OWNERS)
        with self.assertRaises(ValueError):
            self.view([replace(self.rows[0], side="BUY")])

    def test_repeated_offset_across_one_position(self):
        opening, order, rows = sample(B,"1",".6")
        after = Book(ACCOUNT, opening+[order]+rows).at(910)
        with self.assertRaises(ValueError):
            close_by_view(order, rows, after, OWNERS)
