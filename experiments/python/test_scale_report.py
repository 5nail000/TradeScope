"""Synthetic negative controls for process counters and per-symbol archive replays."""
import unittest
from scale_report import FIRST, LAST, INTERVALS, inspect_worker, summarize


def trace():
    rows=[["ready","0","EURUSD","1","6414","1"]]
    for phase in range(-1,4):
        interval=INTERVALS[phase]
        first=5000+phase*64000 if phase>=0 else 1000
        if phase>=0:
            rows.append(["begin",str(phase),str(interval),str(first)])
        previous=FIRST-1
        for elapsed in ([0] if phase<0 else range(0,60001,interval)):
            right=LAST if phase<0 else min(LAST,FIRST+elapsed*5)
            clock=first+elapsed
            ticks=[tick for tick in (FIRST,FIRST,LAST) if previous<tick<=right]
            for t in ticks:
                rows.append(["tick",str(phase),str(t),"1.12","1.13","0","4","0","0"])
            rows.append(["window",*map(str,(phase,clock,previous+1,right,len(ticks),0,11,15,
                                          interval if elapsed else 0,1,clock+1))])
            previous=right
        if phase>=0:
            rows.append(["end",str(phase),str(clock+1),"1"])
    rows.append(["stop","true","260000","1","0"])
    return rows


class ScaleTests(unittest.TestCase):
    def test_cpu_normalized_to_all_processors(self):
        rows=[(t,8,t*10000,100*2**20,80*2**20) for t in range(0,2001,250)]
        stats=summarize(rows,0,2000)
        self.assertEqual(stats["cpu_pct"],12.5)
        self.assertEqual(stats["ram_mib"],100)
        self.assertEqual(stats["private_peak_mib"],80)
        with self.assertRaisesRegex(ValueError,"coverage"):
            summarize(rows,0,4000)

    def test_exact_repeat(self):
        worker=inspect_worker(trace(),0,"EURUSD",5000)
        self.assertEqual(worker["ticks"],3)
        self.assertEqual([len(worker["windows"][i]) for i in range(4)],[241,61,61,241])

    def test_missing_duplicate(self):
        rows=trace()
        start=next(i for i,r in enumerate(rows) if r[:2]==["tick","2"])
        del rows[start]
        rows[start+1][5]="1"
        with self.assertRaisesRegex(ValueError,"ticks or coverage"):
            inspect_worker(rows,0,"EURUSD",5000)

    def test_wrong_cadence(self):
        rows=trace()
        next(r for r in rows if r[:2]==["begin","1"])[2]="250"
        with self.assertRaisesRegex(ValueError,"schedule"):
            inspect_worker(rows,0,"EURUSD",5000)

    def test_gap_and_error(self):
        for index,value in ((3,str(FIRST+1)),(6,"4401")):
            rows=trace()
            next(r for r in rows if r[:2]==["window","1"])[index]=value
            with self.assertRaises(ValueError):
                inspect_worker(rows,0,"EURUSD",5000)

    def test_wrong_symbol_or_incomplete_shutdown(self):
        rows=trace()
        with self.assertRaises(ValueError):
            inspect_worker(rows,0,"GBPUSD",5000)
        with self.assertRaises(ValueError):
            inspect_worker(rows[:-1],0,"EURUSD",5000)


if __name__=="__main__":
    unittest.main()
