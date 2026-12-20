"""Synthetic WARM-03 log checks. No external files or running terminal required."""
import unittest
from warm_compare import FIRST, LAST, compare, fixture, verify


def ticks():
    def row(ms,flag):
        return (str(ms),"1.1","1.2","0",str(flag),"0","0")
    return [[row(FIRST,1),row(FIRST+1250,2),row(FIRST+1250,2),row(LAST,4)],
            [row(FIRST+17,1),row(LAST,8)]]


def log():
    rows=[["start", "6414","false","false","false","EURUSD","GBPUSD",str(FIRST),str(LAST)],
          ["independent","1","1","1"]]
    def warm(i,attempt,end,ok):
        rows.append(["warm",str(i),str(attempt),str(FIRST),str(LAST),"2" if ok else "0","0","10",
                     "true" if ok else "false","history" if ok else "held",str(end)])
        if ok:
            rows.append(["symbol_ready",str(i),str(end)])
    warm(0,1,100,True)
    rows.append(["capture_start","0","250000"])
    warm(1,1,250100,False)
    warm(1,2,1250200,True)
    rows.append(["capture_start","1","1500000"])
    for i,stream in enumerate(ticks()):
        for mode in ("250","1000","0"):
            rows.append(["window",str(i),mode,str(FIRST),str(LAST),str(len(stream)),"0","55"])
            rows.extend([["tick",str(i),mode,*tick] for tick in stream])
        rows.append(["capture_end",str(i),str(61000000+i*1500000)])
    return rows+[["reference","true","true"],["stop","0","0","0","1","20","256","true"]]


class CompareTests(unittest.TestCase):
    def test_symmetric_holds_and_repeated_ticks(self):
        cases=compare(ticks())["cases"]
        for name,fast in (("delay_second",0),("delay_first",1)):
            a,b=cases[name]["shared"],cases[name]["independent"]
            self.assertLess(b["start_ms"][fast],a["start_ms"][fast])
            self.assertEqual(a["exact"],[True,True])
            self.assertEqual(b["exact"],[True,True])
        self.assertEqual(cases["missing_second"]["independent"]["exact"],[True,None])
        self.assertEqual(cases["missing_second"]["shared"]["exact"],[None,None])

    def test_verified_log(self):
        self.assertEqual(fixture(log()),ticks())
        self.assertTrue(verify(log(),ticks())["passed"])

    def test_timer_distance_excludes_clipped_window(self):
        rows=log()
        start=next(i for i,row in enumerate(rows) if row[:3]==["window","0","250"])
        original=rows[start+1:start+5]
        def part(left,right,n):
            return ["window","0","250",str(left),str(right),str(n),"0","55"]
        rows[start:start+5]=[part(FIRST,FIRST+1250,3),*original[:3],
                             part(FIRST+1250,FIRST+21250,2),
                             part(FIRST+21250,LAST,1),original[3]]
        result=verify(rows,ticks())
        self.assertTrue(result["passed"])
        self.assertEqual(result["max_step_250_us"],[4000000,None])

    def test_slow_warm_call_does_not_count_as_injected_hold(self):
        rows=log()
        rows[4][2]="1100000"
        self.assertFalse(verify(rows,ticks())["started_during_delay"])

    def test_loss_of_one_identical_tick(self):
        rows=log()
        rows.pop(next(i for i,r in enumerate(rows) if r[0]=="tick" and r[3]==str(FIRST+1250)))
        self.assertFalse(verify(rows,ticks())["passed"])
        with self.assertRaises(ValueError):
            fixture(rows)

    def test_blocking_both_lanes_is_not_success(self):
        rows=log()
        rows[4][2]="1300000"
        self.assertFalse(verify(rows,ticks())["passed"])

    def test_early_retry_or_capture_rejected(self):
        for index in (4,6):
            rows=log()
            rows[index][2 if index==4 else 10]="1"
            with self.assertRaises(ValueError):
                verify(rows,ticks())

    def test_unavailable_symbol_is_partial(self):
        rows=log()
        rows=[r for r in rows if r[0] in ("start","independent","stop") or
              (r[0]!="reference" and (r[1]=="0" or "held" in r))]
        rows[-1][-1]="false"
        result=verify(rows,ticks())
        self.assertTrue(result["started_during_delay"])
        self.assertFalse(result["completed_while_peer_unavailable"])
        self.assertEqual(result["exact"],[True,None])
        self.assertFalse(result["passed"])

    def test_partial_run_requires_evidence_after_the_other_stream_ends(self):
        rows=log()
        rows=[r for r in rows if r[0] in ("start","independent","stop") or
              (r[0]!="reference" and (r[1]=="0" or "held" in r))]
        rows[1][-1]="310"
        rows[-1][-1]="false"
        rows.insert(-1,["warm","1","2",str(FIRST),str(LAST),"0","0","10","false","held","62000000"])
        result=verify(rows,ticks())
        self.assertTrue(result["completed_while_peer_unavailable"])
        self.assertFalse(result["passed"])
        rows[-1][3]="1"
        self.assertFalse(verify(rows,ticks())["completed_while_peer_unavailable"])


if __name__=="__main__":
    unittest.main()
