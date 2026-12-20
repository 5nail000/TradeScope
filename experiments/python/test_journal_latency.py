"""LAT-03. Synthetic inputs only."""
from dataclasses import replace
from decimal import Decimal as D
import unittest

from journal_latency import Page, compare, freeze, parse
from journal_latency_report import SCOPE, observed, report, reveal


class JournalLatencyTests(unittest.TestCase):
    def setUp(self):
        self.requests, self.pages = observed()
        self.frozen = freeze(SCOPE, self.requests, self.pages, first=1, last=18)
        self.by_id = {d.request.key: d for d in self.frozen.decisions}

    def test_overlap_not_a_second_request(self):
        row = report()
        self.assertEqual((row["unique_rows"], row["repeated_rows"], row["ignored"]), (17, 14, 1))
        self.assertEqual(row["unlinked"], (4,))
        self.assertEqual(sum(row["counts"].values()), 16)
        self.assertEqual(row["counts"]["linked"], 8)
        self.assertEqual(self.by_id["C2"].candidates, (12, 13))
        self.assertEqual(self.by_id["C2"].status, "ambiguous")

    def test_modes_and_control_times_never_resolve_ties(self):
        for key in ("U1", "U2"):
            self.assertEqual(self.by_id[key].status, "ambiguous")
            self.assertIsNone(self.by_id[key].duration)
        changed = tuple(replace(r, call_us=0, reply_us=9999999) for r in reveal())
        self.assertEqual(set(compare(self.frozen, changed)), set(compare(self.frozen, reveal())))
        swapped = tuple(replace(r, mode="async" if r.mode == "sync" else "sync")
                        for r in reversed(self.requests))
        other = freeze(SCOPE, swapped, self.pages, first=1, last=18)
        self.assertEqual([(d.status, d.candidates) for d in self.frozen.decisions],
                         [(d.status, d.candidates) for d in reversed(other.decisions)])

    def test_single_row_for_two_requests_not_credited(self):
        pair = tuple(r for r in self.requests if r.key in ("U1", "U2"))
        page = Page(SCOPE, 10, (self.pages[1].rows[3],))
        result = freeze(SCOPE, pair, [page], first=10, last=10)
        self.assertEqual([d.status for d in result.decisions], ["ambiguous", "ambiguous"])

    def test_action_side_and_volume_match_independently(self):
        self.assertEqual([self.by_id[k].candidates[0] for k in ("P", "U", "C", "U3", "U4")],
                         [7, 8, 9, 17, 16])
        self.assertEqual(self.by_id["M4"].status, "missing")
        self.assertEqual(self.by_id["M5"].status, "invalid_duration")
        self.assertEqual(self.by_id["M6"].status, "no_ticket")
        for key in ("T", "R"):
            self.assertEqual(self.by_id[key].status, "unsupported")
            self.assertNotIn(key, compare(self.frozen, reveal()))

    def test_unknown_unit_or_missing_ticket_does_not_remove_competitor(self):
        original = self.pages[0].rows[0]
        for alternate in (original[1].replace("#101", "-"), original[1].replace("ms", "s")):
            page = Page(SCOPE, 1, (original, ("Trades", alternate)))
            result = freeze(SCOPE, self.requests[:1], [page], first=1, last=2)
            self.assertEqual(result.decisions[0].status, "ambiguous")

    def test_strict_display_precision_and_unit(self):
        base = "market #123 buy EURUSD 1.00 done in "
        for value in ("10", "10 s", "10 us", "NaN ms", "-1 ms", "1.5 ms extra", "1.0.5 ms"):
            self.assertIsNone(parse(base+value)[1])
        self.assertEqual(parse(base+"10 ms")[1].quantum, D(1))
        printed = parse(base+"14,50 ms")[1]
        self.assertEqual((printed.literal, printed.ms, printed.quantum), ("14,50", D("14.50"), D(".01")))

    def test_holes_conflicts_unknown_origin_and_scope_mismatch_block_capture(self):
        first, second, _ = self.pages
        for pages in ([first], [first, replace(second, first=6)], [replace(first, rows=(
                ("Other", first.rows[0][1]),)+first.rows[1:]), second],
                [first, replace(second, rows=(("Trades", "broken"),)+second.rows[1:])]):
            with self.assertRaises(ValueError):
                freeze(SCOPE, self.requests, pages, first=1, last=18)
        for key, value in (("account", "other"), ("session", "next"), ("source", "vps"),
                           ("build", "new"), ("locale", "ru"), ("zone", "other")):
            foreign = replace(SCOPE, **{key: value})
            with self.assertRaises(ValueError):
                freeze(SCOPE, self.requests, [first, replace(second, scope=foreign)], first=1, last=18)

    def test_predeclared_error_limits_and_unknown_precision(self):
        rows = compare(self.frozen, reveal())
        self.assertEqual(rows["C"]["reply"], dict(delta_ms=D("-.101"), tolerance_ms=D(".101"),
                                                 within=True))
        outside = [replace(r, reply_us=r.reply_us+1) if r.key == "C" else r for r in reveal()]
        self.assertFalse(compare(self.frozen, outside)["C"]["reply"]["within"])
        self.assertIsNone(rows["M3"]["reply"]["within"])
        self.assertEqual(rows["M3"]["reply"]["delta_ms"], 0)

    def test_reference_must_match_exactly(self):
        inputs = reveal()
        for bad in (inputs[:-1], inputs+inputs[:1],
                    (replace(inputs[0], scope=replace(SCOPE, session="other")),)+inputs[1:],
                    (replace(inputs[0], reply_us=4999),)+inputs[1:],
                    tuple(replace(r, first_ms=2) if r.key == "P" else r for r in inputs)):
            with self.assertRaises(ValueError):
                compare(self.frozen, bad)

    def test_server_interval_does_not_replace_sender_or_journal(self):
        rows = compare(self.frozen, reveal())
        self.assertEqual(rows["M2"]["first"]["delta_ms"], D("1000"))
        self.assertEqual(rows["M2"]["call"]["delta_ms"], D("1004.85"))
        self.assertEqual(rows["M2"]["reply"]["delta_ms"], D(0))
        self.assertNotIn("first", rows["P"])
        self.assertEqual(self.by_id["M2"].duration.ms, D("1005"))
