"""Synthetic history only. Exact price excursions and eligibility for summaries."""
from dataclasses import replace
from decimal import Decimal as D
import unittest

from history_excursions import attach, distribution_lesson, lesson, sample
from history_quotes import sample as orders
from tick_windows import TickWindow
from tickmill_dashboard import project, render


class HistoryExcursions(unittest.TestCase):
    def setUp(self):
        self.data, self.feeds = sample()

    def test_distribution_reference_and_eligibility(self):
        model = distribution_lesson()
        net = {}
        for row in model["rows"]:
            if row[5] == model["previewSymbol"]:
                net[row[3]] = net.get(row[3], 0)+row[-1]
        reports = {pid:model["excursions"][pid] for pid in net}
        self.assertEqual(len(reports), 14)
        self.assertEqual({pid:r["reason"] for pid,r in reports.items() if not r["points"]},
                         {"213":"no_ticks", "214":"partial_group"})
        self.assertEqual(reports["214"]["observed_points"]["mae"]["value"], "15")
        for metric, expected in (("mae", [2,2,2,3,2,1]), ("mfe", [1,3,2,3,1,2])):
            counts = [0]*6
            for r in reports.values():
                if r["points"]:
                    value = D(r["points"][metric]["value"])
                    counts[sum(value >= edge for edge in [10,25,50,100,200])] += 1
            self.assertEqual(counts, expected)
        winners = {pid for pid,v in net.items() if v>0}
        self.assertEqual(len(winners), 10)
        self.assertEqual(sum(bool(reports[pid]["points"]) for pid in winners), 8)
        self.assertEqual(net["209"], -100)
        self.assertEqual(net["205"], 0)
        self.assertEqual(reports["212"]["ticks"][0]["ask"], "102.40")

    def report(self, pid="101"):
        return attach(self.data, self.feeds)["excursions"][pid]

    def test_sell_extrema_and_evidence(self):
        r = self.report()
        self.assertEqual((r["quality"], r["source"], r["point"]), ("complete", "LAB-1", "0.01"))
        self.assertEqual(r["points"], dict(mae=dict(value="50", index=3), mfe=dict(value="300", index=1)))
        self.assertEqual(r["price"]["mae"]["value"], "0.50")
        self.assertEqual(r["price"]["mfe"]["value"], "3.00")
        self.assertEqual([x["ordinal"] for x in r["ticks"]], [0, 0, 0, 1, 0])
        self.assertEqual(r["ticks"][3]["time"], "2024-01-01 10:00:07.250")
        self.assertEqual(r["ticks"][3]["ask"], "100.50")

    def test_partial_group_only_observed_and_recoverable(self):
        r = self.report("102")
        self.assertEqual(r["reason"], "partial_group")
        self.assertEqual(r["issues"], ["2024-01-01 10:00:07.250"])
        self.assertEqual(r["observed_points"]["mae"]["value"], "10")
        self.assertEqual(r["observed_points"]["mfe"]["value"], "300")
        self.assertIsNone(r["price"])
        self.assertIsNone(r["points"])
        window = self.feeds["LAB-GAP"].window
        ms = window.first+7250
        window.push(ms, ms, self.feeds["LAB-SELL"].window.groups[ms])
        self.assertEqual(self.report("102")["points"], self.report()["points"])

    def test_shared_symbol_ties_zero_and_fees(self):
        r = self.report("106")
        self.assertEqual(len(r["ticks"]), 2)
        self.assertEqual(r["points"]["mae"], dict(value="0", index=None))
        self.assertEqual(r["points"]["mfe"], dict(value="1", index=0))
        rows = [x for x in lesson()["rows"] if x[3] == "106"]
        self.assertEqual((sum(x[12] for x in rows), sum(x[-1] for x in rows)), (100, -100))

    def test_partial_exit_and_midnight(self):
        r = self.report("103")
        self.assertEqual(r["points"], dict(mae=dict(value="25", index=0), mfe=dict(value="40", index=2)))
        self.assertEqual(r["ticks"][0]["time"], "2024-01-01 23:59:55.100")
        self.assertEqual(r["ticks"][2]["time"], "2024-01-02 00:00:01.000")

    def test_no_point_no_ticks_and_absent_feed(self):
        price = self.report("105")
        self.assertIsNone(price["points"])
        self.assertEqual(price["price"]["mfe"]["value"], "0.15")
        self.assertEqual(price["price"]["mae"], dict(value="0", index=None))
        self.assertEqual(self.report("104")["reason"], "no_ticks")
        self.assertIsNone(self.report("104")["observed_price"])
        del self.feeds["LAB-EMPTY"]
        self.assertEqual(self.report("104")["reason"], "unavailable_stream")

    def test_missing_entry_and_unchecked_window(self):
        self.feeds["LAB-SELL"] = replace(self.feeds["LAB-SELL"], checked=False)
        self.assertEqual(self.report()["reason"], "pending_reference")
        self.assertIsNone(self.report()["points"])
        self.data["deals"][0]["price"] = None
        self.assertEqual(self.report()["reason"], "unknown_entry")
        self.assertIsNone(self.report()["observed_price"])

    def test_invalid_pairs_never_confirm(self):
        feed = self.feeds["LAB-SELL"]
        for ask in (None, "", "Infinity", "NaN", "99.80"):
            with self.subTest(ask=ask):
                rows = feed.window.ticks()
                rows[3] = (*rows[3][:2], ask, *rows[3][3:])
                window = TickWindow(feed.window.first)
                window.push(window.first, feed.window.seen, rows)
                self.feeds[feed.symbol] = replace(feed, window=window)
                r = self.report()
                self.assertEqual(r["reason"], "invalid_quote")
                self.assertIsNone(r["price"])
                self.assertFalse(r["ticks"][3]["valid"])
                self.assertEqual(r["observed_points"]["mae"]["value"], "10")

    def test_boundary_order_dispute_and_stale_window(self):
        feed = self.feeds["LAB-SELL"]
        window = TickWindow(feed.window.first)
        rows = feed.window.ticks()
        window.push(window.first, feed.window.seen, [(window.first, *rows[0][1:]), *rows])
        self.feeds[feed.symbol] = replace(feed, window=window)
        self.assertEqual(self.report()["reason"], "boundary_order")
        self.assertEqual(len(self.report()["ticks"]), 5)
        window.push(rows[1][0], rows[1][0], [])
        self.assertEqual(self.report()["reason"], "disputed_ticks")
        self.assertIsNone(self.report()["points"])
        window = TickWindow(feed.window.first)
        window.push(window.first, rows[-1][0], rows)
        self.feeds[feed.symbol] = replace(feed, window=window)
        self.assertEqual(self.report()["reason"], "outside_window")

    def test_ledger_and_order_quotes_are_independent(self):
        expected = project(self.data)
        self.data["deals"].reverse()
        self.data["deals"].append(self.data["deals"][-1].copy())
        model = attach(self.data, self.feeds)
        self.assertEqual({key:model[key] for key in expected}, expected)
        self.assertEqual(sum(r["points"] is not None for r in model["excursions"].values()), 3)
        data, _ = orders()
        report = attach(data, {})["excursions"]
        self.assertNotIn("47", report)
        self.assertTrue(all(r["reason"] == "unavailable_stream" for r in report.values()))
        self.assertNotIn("function excursionCard", render(project(data)))

    def test_no_private_v1_or_mixed_source(self):
        for change in (dict(synthetic=False), dict(profile="tickmill-demo-history-v1")):
            with self.assertRaisesRegex(ValueError, "synthetic v2"):
                attach(dict(self.data, **change), self.feeds)
        self.feeds["LAB-SELL"] = self.feeds["LAB-BUY"]
        with self.assertRaisesRegex(ValueError, "tick source"):
            self.report()
