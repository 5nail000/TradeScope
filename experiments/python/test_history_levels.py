import unittest

from history_levels import lesson, observed_levels
from history_open import inputs


class PositionLevelsTests(unittest.TestCase):
    def setUp(self):
        self.data, _, self.end = inputs()
        self.row = (self.end-9000,"302","OPEN-BUY","99.70","0")

    def path(self,*rows):
        return observed_levels(self.data,"302",rows,self.end)

    def test_partial_exit_and_removal(self):
        model = lesson(self.data,self.end)
        opened = model["302"]
        self.assertTrue(opened["current"])
        self.assertEqual(opened["age"],0)
        self.assertEqual([(r["changed"],r["lots"]) for r in opened["path"] if r.get("changed")],
                         [(["SL"],"0.6"),(["TP"],"0.6")])
        self.assertEqual(opened["path"][-1]["tp"],"0")
        self.assertFalse(any(r.get("gap") for r in opened["path"]))
        closed = model["103"]
        self.assertFalse(closed["current"])
        self.assertEqual(closed["path"][-1]["deal"],"11032")
        self.assertTrue(closed["path"][-2]["gap"])
        self.assertIsNone(closed["path"][-2]["tp"])
        self.assertEqual(closed["path"][-2]["changed"],[])

    def test_replay_order_and_gaps(self):
        late=(self.end,"302","OPEN-BUY","99.70","0.00")
        r=self.path(late,self.row,self.row)
        self.assertEqual(r,self.path(self.row,late))
        self.assertEqual(r["observations"],2)
        self.assertTrue(r["path"][-1]["gap"])
        self.assertEqual(r["path"][-1]["changed"],[])
        self.assertIsNone(self.path()["age"])
        self.assertFalse(self.path(self.row)["current"])

    def test_invalid_samples(self):
        time,*fields=self.row
        for bad in [(time,"301",*fields[1:]),(time,"302","OTHER",None,None),
                    (time,"302","OPEN-BUY","99.80","0"),(time,"302","OPEN-BUY","-1","0"),
                    (self.end+1,*fields),(self.end-11000,*fields),(self.end-7000,*fields)]:
            with self.assertRaises(ValueError):
                self.path(self.row,bad)
        self.data["synthetic"]=False
        with self.assertRaises(ValueError):
            self.path(self.row)
