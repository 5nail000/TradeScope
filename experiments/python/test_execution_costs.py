from dataclasses import replace
from decimal import Decimal as D
import unittest

from execution_costs import Fill, Quote, breakdown, rejection_share


Q0 = Quote(D("99.98"),D("100.00"),100,"A")
D1 = Fill("D1",D(".4"),D("100.00"),120,replace(Q0,at=119))
D2 = Fill("D2",D(".6"),D("100.10"),180,Quote(D("100.06"),D("100.08"),179,"A"))


def buy(fills=(D1,D2), reference=D("100"), first=Q0):
    return breakdown("BUY",reference,100,first,fills,max_age_ms=10,expected_lots=D(1))


class CostsTests(unittest.TestCase):
    def test_exact_components_and_no_double_count(self):
        r = buy([D2,D1,D1])
        self.assertEqual((r["vwap"],r["adverse"],r["spread"]),(D("100.06"),D(".06"),D(".02")))
        self.assertEqual((r["basis"],r["movement"],r["residual"]),(0,D(".048"),D(".012")))
        self.assertEqual(r["basis"]+r["movement"]+r["residual"],r["adverse"])
        self.assertEqual(len(r["fills"]),2)

    def test_exit_sell_and_improvement(self):
        f = Fill("exit",D(1),D("99.90"),120,Quote(D("99.91"),D("99.93"),119,"A"))
        r = breakdown("SELL",D(100),100,Q0,[f],max_age_ms=10,expected_lots=D(1))
        self.assertEqual((r["adverse"], r["basis"],r["movement"],r["residual"]),
                         (D(".10"),D(".02"),D(".07"),D(".01")))
        self.assertEqual(buy(reference=D("100.10"))["adverse"],D("-.04"))

    def test_unknown_reference(self):
        r = buy(reference=None)
        self.assertIsNone(r["adverse"])
        self.assertIsNone(r["basis"])
        self.assertEqual(r["movement"],D(".048"))

    def test_each_bad_quote_keeps_fill(self):
        for bad,reason in [(None,"missing"), (replace(Q0,at=181),"future"), (Q0,"stale"),
                           (replace(D2.quote,source="B"),"mixed_source"),
                           (replace(D2.quote,ordered=False),"ambiguous"),
                           (replace(D2.quote,bid=D(102)),"invalid")]:
            r = buy([D1,replace(D2,quote=bad)])
            self.assertEqual(r["fills"][1]["quote_state"],reason)
            self.assertIsNone(r["movement"])
            self.assertIsNone(r["residual"])
            self.assertEqual(r["adverse"],D(".06"))

    def test_missing_setup_quote(self):
        r = buy(first=None)
        self.assertIsNone(r["spread"])
        self.assertIsNone(r["movement"])
        self.assertEqual(r["residual"],D(".012"))
        self.assertIsNone(buy([D1,replace(D2,quote=replace(D2.quote,source="B"))],first=None)["residual"])

    def test_incomplete_or_conflicting_fills(self):
        for fills in ([D1],[D1,replace(D1,price=D(1))],[D2,replace(D1,at=99)]):
            with self.assertRaises(ValueError):
                buy(fills)

    def test_denominator(self):
        self.assertEqual(rejection_share(["r","r"]),dict(count=1,denominator=None,fraction=None))
        self.assertIsNone(rejection_share([],[])["fraction"])
        self.assertEqual(rejection_share(["r"],["r","a","a"])["fraction"],D(".5"))
        with self.assertRaises(ValueError):
            rejection_share(["r"],["a"])


if __name__ == "__main__":
    unittest.main()
