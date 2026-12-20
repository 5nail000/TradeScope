"""POC-010 independent expectations. No live terminal, data or credentials required."""
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal as D
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from demo_money import collect
from historical_money import excursions, mark, reconcile, usd
from money_cases import BEGIN, CUT, END, FX1, NEW, OLD, USD_SPEC, estimate, partial, path, postings


class ValuationTests(unittest.TestCase):
    def test_instant_selects_both_versions(self):
        old = estimate(CUT - timedelta(milliseconds=1))
        new = estimate(CUT)
        self.assertEqual((old["spec"], old["rate"], old["native"], old["gross_usd"]), ("LAB-1", "FX-1", 50, 55))
        self.assertEqual((new["spec"], new["rate"], new["native"], new["gross_usd"]), ("LAB-2", "FX-2", 100, 120))
        self.assertEqual(estimate(END)["state"], "missing_spec")

    def test_missing_older_inputs(self):
        no_rate = estimate(BEGIN, rates=[replace(FX1, base="GBP")])
        no_spec = estimate(BEGIN, specs=[NEW])
        self.assertEqual((no_rate["state"], no_rate["native"]), ("missing_rate", 50))
        self.assertEqual((no_spec["state"], no_spec["native"]), ("missing_spec", None))
        for r in (no_rate, no_spec):
            self.assertEqual(r["move"], D(".50"))
            self.assertIsNone(r["gross_usd"])

    def test_reciprocal_rate_and_signed_loss(self):
        inverse = replace(FX1, base="USD", quote="EUR", value=D(".8"))
        r = mark(BEGIN, "LAB", "SELL", D(100), D("100.47"), D("100.50"), D(1), [OLD], [inverse])
        self.assertEqual((r["state"], r["native"], r["gross_usd"]), ("divide", -50, D("-62.5")))

    def test_unsupported_mode_is_not_linear(self):
        r = estimate(BEGIN, specs=[replace(OLD, mode="futures")])
        self.assertEqual((r["state"], r["gross_usd"], r["move"]), ("unsupported_mode", None, D(".50")))

    def test_invalid_or_conflicting_inputs(self):
        for inputs in [dict(specs=[OLD, OLD]), dict(rates=[FX1, FX1]), dict(rates=[replace(FX1, value=D(0))]),
                       dict(specs=[replace(OLD, price_step=D(".04"))]), dict(specs=[replace(OLD, source="")]),
                       dict(specs=[replace(OLD, lot_step=D(".3"))]), dict(specs=[replace(OLD, contract=D(-1))])]:
            with self.subTest(inputs=inputs), self.assertRaises(ValueError):
                estimate(BEGIN, **inputs)
        with self.assertRaises(ValueError):
            estimate(BEGIN.replace(tzinfo=None))

    def test_partial_uses_remaining_lots(self):
        p = partial()
        self.assertEqual((p["realized"], p["residual"]["lots"], p["residual"]["gross_usd"]), (24, D(".6"), 30))
        self.assertEqual((p["total"], p["snapshot_difference"]), (54, 0))
        for specs in ([OLD], []):
            unknown = partial(specs)
            self.assertEqual((unknown["realized"], unknown["residual"]["move"]), (24, D(".5")))
            self.assertIsNone(unknown["total"])
            self.assertIsNone(unknown["snapshot_difference"])

    def test_same_currency_ignores_fx(self):
        r = estimate(BEGIN, specs=[USD_SPEC], rates=[FX1])
        self.assertEqual((r["state"], r["rate"], r["gross_usd"]), ("identity", None, 50))

    def test_path_is_not_peak_drawdown(self):
        r = path()
        self.assertEqual(r["path"], [-2, 300, -10, -50, 120])
        self.assertEqual((r["loss"], r["gain"], r["drawdown"]), (50, 300, 350))
        self.assertEqual(r["marks"][2]["at"], r["marks"][3]["at"])
        self.assertEqual(path(gap=True)["path"], [-2, 300, -10, 120])
        self.assertIsNone(path(gap=True)["loss"])
        with self.assertRaises(ValueError):
            excursions(r["marks"][::-1])
        with self.assertRaises(ValueError):
            excursions([r["marks"][0], dict(r["marks"][1], lots=D(".6"))])


def posting(ticket, kind, value):
    return SimpleNamespace(ticket=ticket, type=kind, profit=value, commission=0, swap=0, fee=0, order=100)


class PostingTests(unittest.TestCase):
    def test_entry_exit_and_retry(self):
        r = postings()
        self.assertEqual(r["records"], 2)
        self.assertEqual(r["components"], dict(profit=24, commission=-2, swap=-1, fee=D("-.50")))
        self.assertEqual((r["trading"], r["difference"]), (D("20.50"), 0))

    def test_account_adjustments_and_credit(self):
        rows = [posting(1, "cash", 100), posting(2, "credit", 10), posting(3, "buy", -3), posting(4, "fee", -1)]
        r = reconcile(rows, D(96), trade_types=("buy", "sell"), credit_type="credit")
        self.assertEqual((r["credit"], r["other"], r["trading"], r["difference"]), (10, 99, -3, 0))

    def test_final_rounding_only(self):
        self.assertEqual(usd(D("-.005")), D("-.01"))
        rows = [posting(i, "buy", D(".004")) for i in range(3)]
        r = reconcile(rows, D(".01"), trade_types=("buy",), credit_type="credit")
        self.assertEqual((r["trading"], r["difference"]), (D(".012"), 0))

    def test_conflict_and_invalid_amount(self):
        for value in (D(2), D("NaN")):
            with self.assertRaises(ValueError):
                reconcile([posting(1, 0, 1), posting(1, 0, value)], D(1), trade_types=(0,), credit_type=3)


class DemoReadTests(unittest.TestCase):
    def setUp(self):
        self.terminal = SimpleNamespace(trade_allowed=False, build=1)
        self.account = SimpleNamespace(trade_allowed=False, currency="USD", currency_digits=2, balance=12)
        self.mt = SimpleNamespace(DEAL_TYPE_BUY=0, DEAL_TYPE_SELL=1, DEAL_TYPE_CREDIT=3)
        check = patch("demo_money.confirm", return_value=(self.terminal, self.account))
        for p in (check, patch("demo_money.time.sleep"), patch("builtins.print")):
            p.start()
            self.addCleanup(p.stop)

    def test_wait_for_orders_and_repeat(self):
        deals = [posting(1, 0, 12)]
        orders = [SimpleNamespace(ticket=100)]
        snapshots = iter([([], []), (deals, []), (deals, [SimpleNamespace(ticket=101)]),
                          (deals, orders), (deals, orders)])
        def next_deals(*_):
            self.snapshot = next(snapshots)
            return self.snapshot[0]

        self.mt.history_deals_get = next_deals
        self.mt.history_orders_get = lambda *_: self.snapshot[1]
        self.assertEqual(collect(self.mt, None, 1)["difference"], 0)
        self.assertIsNone(next(snapshots, None))

    def test_mismatch_does_not_pass(self):
        self.mt.history_deals_get = lambda *_: [posting(1, 0, 11)]
        self.mt.history_orders_get = lambda *_: [SimpleNamespace(ticket=100)]
        with self.assertRaisesRegex(SystemExit, "differs"):
            collect(self.mt, None, 1)

    def test_guard_before_history(self):
        for obj, field, invalid in [(self.terminal, "trade_allowed", True), (self.account, "trade_allowed", True),
                                    (self.account, "currency", "EUR"), (self.account, "currency_digits", 3)]:
            with patch.object(obj, field, invalid), self.assertRaises(SystemExit):
                collect(self.mt, None, 1)


if __name__ == "__main__":
    unittest.main()
