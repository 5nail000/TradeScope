"""Deterministic checks for scheduling, coverage and clock errors."""
import unittest
from stage_report import FIRST,LAST,aggregate,check_pairs,counters,inspect


def fixture():
    meta=dict(strategy=1,rotation=3,warm=10000,symbols=[f"S{i}" for i in range(10)])
    ref=[[str(t),"1","2","0","0","0","0"] for t in (FIRST,FIRST,LAST)]
    rows=[["ready","4","S4","9000","6414","1","1"]]
    def data(i,clock,left,right,items,gap):
        rows.extend([["tick",str(i),*t] for t in items])
        rows.append(["window",*map(str,(i,clock,left,right,len(items),0,100,200,gap,1,clock+1))])
    data(-1,10500,FIRST,LAST,ref,0)
    rows.append(["capture","10000","10501"])
    prev=FIRST-1
    for t in range(0,15001,250):
        right=min(LAST,FIRST+20*t)
        data(0,10501+t,prev+1,right,[tick for tick in ref if prev<int(tick[0])<=right],250 if t else 0)
        prev=right
    rows.append(["stop","true","25502","1","0"])
    return rows,meta,ref


class StageTests(unittest.TestCase):
    def test_release_and_first_tick(self):
        rows,meta,ref=fixture()
        r=inspect(rows,4,meta,ref)
        self.assertEqual((r["start"],r["ready"],r["first_tick"],r["max_gap"]),(500,501,502,250))
        self.assertEqual(r["gaps_1s"],0)

    def test_false_early_release(self):
        rows,meta,ref=fixture()
        rows[4][2]="10499"
        with self.assertRaisesRegex(ValueError,"release"):
            inspect(rows,4,meta,ref)

    def test_duplicate_tick_loss_and_premature_data(self):
        rows,meta,ref=fixture()
        with self.assertRaisesRegex(ValueError,"mismatch"):
            inspect(rows,4,meta,ref[1:])
        rows[5][2]="10500"
        with self.assertRaisesRegex(ValueError,"before warm"):
            inspect(rows,4,meta,ref)

    def test_no_discontinuities_or_gaps_in_evidence(self):
        for index,value in ((3,str(FIRST+1)),(6,"4401"),(9,"300")):
            rows,meta,ref=fixture()
            rows[8][index]=value
            with self.assertRaises(ValueError):
                inspect(rows,4,meta,ref)

    def test_slowest_member_controls_next_pair(self):
        lanes=[dict(start=100*(i//2),warm_end=100*(i//2+1)) for i in range(10)]
        check_pairs(lanes)
        lanes[1]["warm_end"]+=1
        with self.assertRaisesRegex(ValueError,"Pair"):
            check_pairs(lanes)

    def test_cpu_averaged_over_second_not_largest_sample(self):
        rows=[(t,8,1000000 if t>=10200 else 0,2**20,2**20) for t in range(4000,18100,100)]
        r=counters(rows,10000)
        self.assertEqual(r["peak"],1.25)
        self.assertEqual(r["ram_delta"],0)
        with self.assertRaisesRegex(ValueError,"sampling gap"):
            counters([r for r in rows if not 12000<=r[0]<=12300],10000)

    def test_incomplete_block(self):
        with self.assertRaisesRegex(ValueError,"balanced"):
            aggregate([dict(block=1,mode="A",start=1)])


if __name__=="__main__":
    unittest.main()
