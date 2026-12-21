"""Synthetic demo records. No broker connection or account identifiers."""
import unittest
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from types import SimpleNamespace

from tickmill_capture import capture
from tickmill_dashboard import build, imported_snapshot, project, render, stamp


def snapshot():
    first = dict(ticket="11", order="10", time_msc=1704067199999, type=0, entry=0,
                 position_id="17", magic="101", reason=3, volume=0.3, price=1.1,
                 commission=-0.2, profit=0, fee=0, swap=0, symbol="T")
    close = dict(first, ticket="12", order="21", time_msc=1704067200000, type=1, entry=1,
                 reason=0, magic="0", volume=0.1, price=1.2, profit=12.3, swap=-0.4,
                 commission=-0.1, fee=-0.05)
    return dict(profile="tickmill-demo-history-v1", server="Tickmill-Demo", currency="USD",
                deals=[dict(first, ticket="9", type=2, profit=100, commission=0), first, close],
                positions=[dict(identifier="17", type=0, symbol="T", price_open=1.1,
                                price_current=1.2, volume=0.2, profit=4.5, swap=-0.25)],
                balance="111.55", equity="115.80", credit="0", captured="synthetic", build=0, orders=2)


class HistoryProfileTests(unittest.TestCase):
    def test_source_days_keep_funding_separate_and_preserve_group_key(self):
        data = dict(snapshot(), captured="2023-12-31T22:15:00+00:00")
        data["deals"].append(data["deals"][2].copy())
        result = imported_snapshot(data)
        self.assertEqual(result["importedDays"], {
            "2023-12-31":dict(count=1, booked=-20, external=10000),
            "2024-01-01":dict(count=1, booked=1175, external=0)})
        def key(model):
            return next(s for s in render(model).splitlines() if s.startswith("const settingsKey="))
        self.assertEqual(key(result),key(project(data)))
        self.assertNotIn("openExcursions", result)
        self.assertNotIn("floatingSnapshots", result)

    def test_shift_between_days_rejected_even_if_balance_matches(self):
        data = dict(snapshot(), captured="2024-01-02T12:00:00+00:00")
        model = project(data)
        model["rows"][0][0] = model["rows"][1][0]
        with patch("tickmill_dashboard.project", return_value=model):
            with self.assertRaisesRegex(ValueError, "Daily posting mismatch"):
                imported_snapshot(data)

    def test_saved_profiles_and_refused_rebuild_preserve_previous_page(self):
        from test_order_timing import sample
        with TemporaryDirectory() as work, patch("tickmill_dashboard.PRIVATE", Path(work)):
            for orders, suffix, data in [(False,"",dict(snapshot(),captured="2024-01-02T12:00:00+00:00")),
                                          (True,"-v2",sample())]:
                source = Path(work)/f"history{suffix}.json"
                target = Path(work)/f"TradeScope-Tickmill{suffix}.html"
                source.write_text(json.dumps(data),encoding="utf-8")
                build(orders)
                expected = target.read_bytes()
                self.assertIn(b'"importedDays":',expected)
                self.assertEqual(b'"timing":' in expected,orders)
                for change in (dict(synthetic=True),dict(balance="0"),dict(captured="2024-01-01"),
                               dict(profile="other")):
                    source.write_text(json.dumps(dict(data,**change)),encoding="utf-8")
                    with self.assertRaises(ValueError):
                        build(orders)
                    self.assertEqual(target.read_bytes(),expected)

    def test_partial_manual_exit_and_open_remainder(self):
        data = project(snapshot())
        self.assertEqual([x[-1] for x in data["rows"]], [-20, 1175])
        self.assertEqual(data["rows"][1][4:10], ["101","T",1,1,0,"0"])
        self.assertEqual(data["positions"][0][1], "101")
        self.assertEqual(data["balance"], 11155)
        self.assertEqual(data["equity"], 11580)
        self.assertEqual(data["funds"][0][-1], 10000)
        self.assertEqual(stamp(1704067199999), "2023-12-31 23:59:59.999")
        self.assertEqual(data["rows"][1][0], "2024-01-01 00:00:00.000")

    def test_duplicate_and_conflict(self):
        data = snapshot()
        data["deals"].reverse()
        data["deals"].append(data["deals"][0])
        self.assertEqual(project(data), project(snapshot()))
        data["deals"].append(dict(data["deals"][0], fee=-1))
        with self.assertRaisesRegex(ValueError, "Conflicting ticket"):
            project(data)

    def test_manual_origin_even_with_expert_exit(self):
        data = snapshot()
        data["deals"][1].update(reason=1, magic="0")
        data["deals"][2].update(reason=3, magic="202")
        self.assertEqual([r[4] for r in project(data)["rows"]], ["manual", "manual"])

    def test_reject_incomplete_or_unclassified_financial_data(self):
        for k, v in (("balance", "110"), ("equity", "0"), ("positions", []),
                     ("credit", "10"), ("currency", "EUR")):
            with self.subTest(k=k), self.assertRaises(ValueError):
                project(dict(snapshot(), **{k: v}))
        for change in (dict(position_id="99"), dict(type=13), dict(entry=2),
                       dict(volume=0.5), dict(fee=0.005), dict(symbol="OTHER")):
            data = snapshot()
            data["deals"][2].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                project(data)

    def test_capture_stops_before_history_if_trading_enabled(self):
        for local, permission in ((True, False), (False, True)):
            terminal = SimpleNamespace(trade_allowed=local)
            account = SimpleNamespace(trade_allowed=permission)
            with patch("tickmill_capture.confirm", return_value=(terminal, account)), self.assertRaises(SystemExit):
                capture(None, None, None)
