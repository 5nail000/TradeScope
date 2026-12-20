from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from share_lab import sample, review, render, owner_preview


class Disclosure(unittest.TestCase):
    def setUp(self):
        self.rows = sample()
        self.full = [r.uid for r in self.rows[:7]]
        self.base = self.full[:6]

    def test_difference_reveals_one(self):
        with TemporaryDirectory() as folder:
            for name,ids in (("first",self.full),("second",self.base)):
                path = Path(folder)/(name+".html")
                path.write_bytes(render(self.rows,ids,"detail"))
                data = path.read_text(encoding="utf-8")
                self.assertNotRegex(data,r"PRIVATE_|USDJPY|9 123\.45|<script|https?:|<!--|<meta name=.author")
                self.assertEqual(data.count("<td>"),4*len(ids))
                self.assertEqual("XAUUSD" in data,name=="first")
            a = review(self.rows,self.full,"detail")
            b = review(self.rows,self.base,"detail",[self.full])
            self.assertEqual((a["unique"],a["net"]-b["net"]),(1,-73129))
            self.assertEqual(b["overlaps"],[(6,0,1)])

    def test_no_hidden_or_row_values(self):
        data = render(self.rows,self.full,"broad").decode()
        self.assertIn("[-500, 0)",data)
        self.assertIn("5–9",data)
        self.assertNotRegex(data,r"PRIVATE_|2026-|EURUSD|XAUUSD|USDJPY|0\.37|731\.29|250\.29|<td|<script|https?:|<!--")
        variants = [replace(r,time="2026-03-01 11:00",hundredths=90,private="UNTRUSTED",cents=r.cents+1)
                    for r in self.rows]
        self.assertEqual(data.encode(),render(variants,self.full,"broad"))

    def test_intersection_and_small_sets(self):
        for keys,other in ((self.full,[self.base]),(self.base,[self.full]),(self.base[:4],[]),
                           (self.full,[self.full]),(self.base,[[self.base[1]]])):
            with self.assertRaises(ValueError):
                render(self.rows,keys,"broad",other)
        self.assertIn(b"USD",render(self.rows,self.full,"broad",[[self.rows[-1].uid]]))

    def test_outside_row_cannot_affect_bytes(self):
        for mode in ("detail","broad"):
            self.assertEqual(render(self.rows,self.full,mode),
                             render(self.rows[:-1]+[self.rows[0]],self.full*2,mode))

    def test_conflict_invalid_values_and_markup(self):
        for changes in (dict(symbol="<script>"),dict(time="2026-02-31 13:15"),dict(cents=True),
                        dict(hundredths=-2)):
            with self.assertRaises(ValueError):
                render([replace(self.rows[0],**changes),*self.rows[1:]],self.full,"detail")
        with self.assertRaises(ValueError):
            review(self.rows+[replace(self.rows[0],cents=0)],self.full,"detail")
        with self.assertRaises(ValueError):
            review(self.rows,["bad"],"broad")

    def test_preview(self):
        target = Path(__file__).resolve().parents[1]/"preview"/"TradeScope-Disclosure.html"
        self.assertEqual(target.read_bytes(),owner_preview())
        self.assertIn(b"-731.29 USD",owner_preview())
        self.assertNotIn(b"PRIVATE_",owner_preview())
