"""HISTORY-10. Synthetic time boundaries, separate trade and quote histories."""
from copy import deepcopy
from dataclasses import replace
from decimal import Decimal as D
import unittest

from execution_costs import Quote
from history_quotes import Stream, attach, lesson, sample
from tickmill_dashboard import project


class HistoryQuoteTests(unittest.TestCase):
    def test_sides_partial_fills_and_no_financial_adjustments(self):
        data, streams = sample()
        model = attach(data, streams)
        original = project(data)
        for key in original:
            self.assertEqual(model[key], original[key])
        self.assertEqual(model["balance"], 10860)
        buy, sell = (model["quotes"][ticket] for ticket in ("10", "21"))
        self.assertEqual(buy["events"][1]["adverse"], "-0.01")
        self.assertEqual((buy["movement"], buy["residual"]), ("0.04", "-0.01"))
        self.assertEqual((sell["vwap"], sell["movement"], sell["residual"]),
                         ("100.116", "0.068", "0.016"))
        self.assertIsNone(sell["adverse"])
        self.assertEqual([e["spread"] for e in sell["events"]], ["0.02", "0.03", "0.05"])
        self.assertEqual([e["age_ms"] for e in sell["events"]], [2, 1, 4])
        self.assertEqual([e["adverse"] for e in sell["events"][1:]], ["0.01", "0.02"])
        self.assertEqual(D(sell["movement"])+D(sell["residual"]), D("100.20")-D(sell["vwap"]))

    def test_reversed_delivery_duplicates_and_future_prices(self):
        data, streams = sample()
        expected = attach(data, streams)
        data["deals"].reverse()
        data["deals"].append(deepcopy(data["deals"][2]))
        data["order_rows"].append(deepcopy(data["order_rows"][1]))
        ticks = streams["LAB-A"].quotes
        streams["LAB-A"] = Stream("LAB-A", "LAB-1", reversed(ticks[:-1]))
        self.assertEqual(attach(data, streams), expected)
        data["deals"][-1]["price"] = "999"
        with self.assertRaisesRegex(ValueError, "Conflicting ticket"):
            attach(data, streams)

    def test_unknown_prices_are_not_zeros(self):
        reports = lesson()["quotes"]
        for key, states in (("30", ["future", "stale"]), ("31", ["ambiguous", "ok", "gap"]),
                            ("40", ["missing", "missing"])):
            r = reports[key]
            self.assertEqual([e["state"] for e in r["events"]], states)
            self.assertEqual(r["vwap"], "100.00")
            self.assertIsNone(r["movement"])
            self.assertIsNone(r["residual"])
            for e in r["events"]:
                if e["state"] != "ok":
                    self.assertTrue(all(e.get(k) is None for k in ("bid", "ask", "spread", "adverse")))
        self.assertEqual(reports["31"]["events"][1]["spread"], "0.00")
        self.assertEqual(reports["31"]["events"][1]["adverse"], "0.00")
        self.assertIsNone(reports["30"]["events"][0]["quote_time"])
        self.assertEqual(reports["30"]["events"][1]["age_ms"], 11)

    def test_exact_time_and_age_limit(self):
        q = Quote(D(1), D(2), 100, "A")
        stream = Stream("T", "A", [q])
        for at, state in ((99, "future"), (100, "ambiguous"), (110, "ok"), (111, "stale")):
            self.assertEqual(stream.before(at, "BUY")[1]["state"], state)
        self.assertEqual(stream.before(100, "BUY", same_time_before=True)[0], q)
        tied = Stream("T", "A", [q, replace(q, ask=D(3))])
        self.assertEqual(tied.before(101, "SELL")[1]["state"], "ambiguous")

    def test_gap_requires_another_pair_and_invalid_latest_blocks_older_price(self):
        q = Quote(D(1), D(2), 100, "A")
        stream = Stream("T", "A", [q, replace(q, at=105)], gaps=[(101, 105)])
        self.assertEqual(stream.before(104, "BUY")[1]["state"], "gap")
        self.assertEqual(stream.before(106, "BUY")[1]["state"], "ok")
        for bid in (D(3), D(0), D("NaN"), None):
            bad = Stream("T", "A", [q, replace(q, at=101, bid=bid)])
            selected, details = bad.before(102, "SELL")
            self.assertIsNone(selected)
            self.assertEqual(details["state"], "invalid")

    def test_missing_one_fill_blocks_weighted_comparison_only(self):
        data, streams = sample()
        stream = streams["LAB-A"]
        streams["LAB-A"] = Stream(stream.symbol, stream.source, stream.quotes[:-2])
        r = attach(data, streams)["quotes"]["21"]
        self.assertEqual(r["events"][1]["adverse"], "0.01")
        self.assertEqual(r["events"][2]["state"], "stale")
        self.assertEqual((r["vwap"], r["movement"], r["residual"]), ("100.116", None, None))
        streams["LAB-A"] = Stream(stream.symbol, stream.source, stream.quotes[3:])
        r = attach(data, streams)["quotes"]["21"]
        self.assertEqual((r["movement"], r["residual"]), (None, "0.016"))

    def test_cancellation_and_unreconciled_volume(self):
        data, streams = sample()
        order = data["order_rows"][1]
        order.update(volume_initial="1.2", volume_current="0.2", state=2)
        r = attach(data, streams)
        self.assertEqual(r["quotes"]["21"]["vwap"], "100.116")
        self.assertIsNone(r["timing"]["21"]["full_ms"])
        order.update(volume_current=0, state=4)
        r = attach(data, streams)
        self.assertEqual(r["timing"]["21"]["quality"], "missing_volume")
        self.assertNotIn("21", r["quotes"])

    def test_isolation(self):
        data, streams = sample()
        with self.assertRaisesRegex(ValueError, "synthetic"):
            attach(dict(data, synthetic=False), streams)
        with self.assertRaisesRegex(ValueError, "Mixed"):
            Stream("LAB-A", "B", streams["LAB-A"].quotes)
        streams["LAB-A"] = streams["LAB-B"]
        with self.assertRaisesRegex(ValueError, "Mismatched"):
            attach(data, streams)
