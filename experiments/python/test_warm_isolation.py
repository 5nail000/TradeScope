"""Synthetic fixture for cross-chart comparison, without connecting to MT5."""
import unittest
from warm_compare import FIRST, LAST
from warm_isolation import report
from test_warm_compare import ticks


def sample(role):
    rows=[["isolation",str(role),"1000","6414",str(FIRST),str(LAST)]]
    for i in ((0,1) if role==0 else (role-1,)):
        if i==1:
            rows.append(["pause","2000","6000"])
        rows.append(["prepare",str(i),"4","0","30","1000"])
        for mode in ("250","1000","0"):
            rows.append(["window",str(i),mode,str(FIRST),str(LAST),"4","0","50"])
            rows.extend([["tick",str(i),mode,*tick] for tick in ticks()[i]])
        starts=[1000,6200] if role==0 else list(range(1000,6500,250))
        for t in starts:
            rows.append(["sample",str(i),str(t),str(FIRST)])
    rows.append(["stop","0","0","0","0","22","6","true"])
    return rows


class IsolationTests(unittest.TestCase):
    def setUp(self):
        self.logs=list(map(sample,range(3)))

    def test_isolation(self):
        r=report(self.logs,ticks())
        self.assertTrue(r["observed"])
        self.assertEqual(r["shared"]["max_gap_ms"],5200)
        self.assertEqual(r["separate"]["max_gap_ms"],250)
        self.assertEqual(r["separate"]["during"],15)

    def test_both_blocked(self):
        self.logs[1]=[v for v in self.logs[1] if v[0]!="sample" or int(v[2]) not in range(2001,6000)]
        self.assertFalse(report(self.logs,ticks())["observed"])

    def test_unrelated_streams(self):
        pause=next(v for v in self.logs[2] if v[0]=="pause")
        pause[1:]=["8000","12000"]
        with self.assertRaisesRegex(ValueError,"overlap"):
            report(self.logs,ticks())

    def test_corrupt_tick(self):
        next(v for v in self.logs[1] if v[0]=="tick")[4]="0.9"
        with self.assertRaisesRegex(ValueError,"discrepancy"):
            report(self.logs,ticks())

    def test_duplicate_role(self):
        with self.assertRaisesRegex(ValueError,"role"):
            report([self.logs[0],self.logs[2],self.logs[2]],ticks())

    def test_overflow(self):
        self.logs[1][-1][3]="1"
        with self.assertRaisesRegex(ValueError,"overflow"):
            report(self.logs,ticks())


if __name__=="__main__":
    unittest.main()
