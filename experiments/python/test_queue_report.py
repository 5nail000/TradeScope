"""Synthetic audit controls for the shared admission log, independent of MT5."""
from copy import deepcopy
import unittest

from queue_report import ORDER, audit, validate_worker


def make_meta(strategy=3):
    return dict(strategy=strategy,blocked=3,fault=2,warm=1000,
                symbols=[f"S{i}" for i in range(10)])


def history():
    return [
        (1,"grant",3,1000,0),(2,"grant",8,1000,1),
        (3,"release",3,1050,2050),(4,"grant",1,1050,2),
        (5,"release",1,1350,-2),(6,"grant",6,1350,3),
        (7,"release",8,1400,-2),(8,"grant",2,1400,4),
        (9,"release",2,1700,-2),(10,"grant",4,1700,5),
        (11,"release",6,1800,-2),(12,"grant",9,1800,6),
        (13,"release",9,2050,-2),(14,"grant",3,2050,0),
        (15,"release",3,2100,4100),(16,"grant",0,2100,7),
        (17,"release",4,2300,-2),(18,"grant",5,2300,8),
        (19,"release",0,2450,-2),(20,"grant",7,2450,9),
        (21,"release",5,2700,-2),(22,"release",7,2750,-2),
        (23,"grant",3,4100,0),(24,"release",3,4100,8100),
        (25,"grant",3,8100,0),(26,"release",3,8100,16100)]


class QueueTests(unittest.TestCase):
    def test_priority_and_retry(self):
        self.assertEqual(ORDER,[3,8,1,6,2,4,9,0,5,7])
        attempts,done=audit(history()[::-1],make_meta())
        self.assertEqual(done,set(range(10))-{3})
        self.assertEqual([x["granted"] for x in attempts[3]],[1000,2050,4100,8100])
        self.assertEqual(attempts[1][0]["granted"],1050)

    def test_cannot_bypass_pair_in_c(self):
        with self.assertRaisesRegex(ValueError,"pair"):
            audit(history(),make_meta(2))

    def test_third_concurrent_slot(self):
        events=history()
        events[2]=(3,"grant",1,1050,2)
        with self.assertRaisesRegex(ValueError,"concurrent"):
            audit(events,make_meta())

    def test_lower_tier_cannot_overtake_due_retry(self):
        events=history()
        events[13]=(14,"grant",0,2050,7)
        with self.assertRaisesRegex(ValueError,"Priority"):
            audit(events,make_meta())

    def test_retry_cannot_jump_backoff(self):
        events=history()
        events[2]=(3,"release",3,1050,2051)
        with self.assertRaisesRegex(ValueError,"retry"):
            audit(events,make_meta())

    def test_missing_event_and_unreleased_slot(self):
        for events in [history()[1:],history()[:-1]]:
            with self.assertRaises(ValueError):
                audit(events,make_meta())

    def test_verified_timeout_has_no_ticks(self):
        attempts,done=audit(history(),make_meta())
        rows=[["ready","3","S3","0","6414","3","0","0"]]
        for n,t in enumerate((1050,2100,4100,8100),1):
            rows.extend([["attempt",str(n),str(t)],["injected",str(n),str(t)]])
        rows.extend([["timeout","13000","4"],["stop","false","13000","4","0"]])
        result=validate_worker(rows,3,make_meta(),attempts[3],False,[])
        self.assertIsNone(result["ready"])
        for bad in (["tick","0","1"],["offline","4500"]):
            with self.assertRaises(ValueError):
                validate_worker(rows[:-2]+[bad]+rows[-2:],3,make_meta(),attempts[3],False,[])
        altered=deepcopy(attempts[3])
        altered[1]["retry"]-=1
        with self.assertRaisesRegex(ValueError,"early"):
            validate_worker(rows,3,make_meta(),altered,False,[])


if __name__=="__main__":
    unittest.main()
