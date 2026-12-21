import unittest
from decimal import Decimal as D

from execution_costs import Quote
from history_fill_quotes import lesson, millis, reference
from history_open import lesson as day
from history_quotes import Stream


class FillReferenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = day()

    def test_signed_execution_side_and_points(self):
        refs = self.data["fillQuotes"]["items"]
        self.assertEqual(len(refs),len(self.data["rows"]))
        for key,basis,price,points in [("13010","Bid","-0.02","-2"),("13020","Ask","0.03","3"),
                                      ("13021","Bid","0.00","0"),("11011","Ask","0.00","0"),
                                      ("11032","Bid","0.00","0"),("13050","Ask","0.01",None)]:
            r = refs[key]
            self.assertEqual((r["basis"],r["adverse"],r["points"]),(basis,price,points))
        self.assertEqual(refs["11030"]["age_ms"],10)
        self.assertEqual(refs["11032"]["tickIndex"],3)
        self.assertEqual(refs["11021"]["state"],"gap")
        self.assertEqual(refs["11061"]["state"],"ambiguous")
        self.assertEqual(refs["13030"]["state"],"missing")
        self.assertEqual(refs["11051"]["state"],"stale")
        self.assertEqual(sum(refs[r[1]]["state"]=="ok" for r in self.data["rows"] if r[0].startswith("2024-01-02")),5)

    def test_unknown_quote_and_unrelated_symbol(self):
        row = self.data["rows"][0]
        def tick(age):
            return Quote(D("99.98"),D("100.00"),millis(row[0])-age,"LAB")
        for ages,state in [([0],"ambiguous"),([1,1],"ambiguous"),([-1],"future"),([11],"stale")]:
            r = reference(row,Stream(row[5],"LAB",list(map(tick,ages))),"0.01")
            self.assertEqual(r["state"],state)
            self.assertIsNone(r["adverse"])
            self.assertIsNone(r["spread"])
        with self.assertRaises(ValueError):
            reference(row,Stream("OTHER","LAB",[tick(1)]),"0.01")
        with self.assertRaises(ValueError):
            lesson(dict(self.data,synthetic=False))
