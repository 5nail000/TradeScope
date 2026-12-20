"""Synthetic controls for WARM-07, without a terminal or a private archive."""
import unittest

from guard_report import read_events
from queue_report import ALL, ORDER, TIERS, audit


def fixture(fatal=False, both=False):
    meta=dict(strategy=3, mode=1, fault=5 if both else 4, blocked=8 if both else 3,
              symbols=[f"S{i}" for i in range(10)], warm=1000, fatal=fatal)
    lost=set(ORDER[:2 if both else 1])
    logs=[]
    for i,name in enumerate(meta["symbols"]):
        rows=[["ready",str(i),name,"980","6414","3",str(ORDER.index(i)),str(TIERS[i])],
              ["settings","1",str(meta["fault"]),str(meta["blocked"])]]
        if i in lost:
            rows.extend([["attempt","1","1010"],["abandon","1010"],
                         ["fatal_probe","1015"] if fatal else ["stop","false","1015","1","0"]])
        logs.append(rows)
    events=[("grant",3,1000,0),("grant",8,1000,1)]
    for i in ORDER[:2]:
        events.append(("reclaim",i,1030,0) if i in lost else ("release",i,1030,-2))
    for idx,i in enumerate(ORDER[2:],2):
        events.extend([("grant",i,1050,idx),("release",i,1050,-2)])
    for seq,(op,i,clock,value) in enumerate(events,1):
        logs[i if op=="release" else 0].append([op,*map(str,(seq,i,clock,value))])
    return logs,meta


class GuardTests(unittest.TestCase):
    def test_owner_lost_without_deinit(self):
        history,ready,stopped=read_events(*fixture(fatal=True))
        self.assertEqual(ready,ALL-{3})
        self.assertEqual(history[3][0]["reclaimed"]-stopped[3],15)

    def test_recover_both_in_order(self):
        history,ready,stopped=read_events(*fixture(both=True))
        self.assertEqual(ready,ALL-{3,8})
        self.assertEqual(set(stopped),{3,8})
        self.assertEqual(history[1][0]["granted"],1050)

    def test_cannot_use_planned_stop_as_fault_or_reverse(self):
        for fatal in (True,False):
            logs,meta=fixture(fatal=fatal)
            meta["fatal"]=not fatal
            with self.assertRaises(ValueError):
                read_events(logs,meta)

    def test_stalled_owner_still_owns_slot(self):
        with self.assertRaisesRegex(ValueError,"Invalid reclaim"):
            audit([(1,"grant",3,1000,0),(2,"grant",8,1000,1),(3,"reclaim",3,6000,0)],
                  dict(warm=1000,strategy=3),departed={})

    def test_reclaim_before_exit(self):
        logs,meta=fixture()
        logs[3][-1][2]="1070"
        with self.assertRaisesRegex(ValueError,"Invalid reclaim"):
            read_events(logs,meta)

    def test_false_observer(self):
        logs,meta=fixture()
        logs[0][4][-1]="5"
        with self.assertRaisesRegex(ValueError,"Wrong writer"):
            read_events(logs,meta)

    def test_repeated_reclaim(self):
        logs,meta=fixture(both=True)
        logs[0][5][2]="3"
        with self.assertRaisesRegex(ValueError,"Invalid reclaim"):
            read_events(logs,meta)

    def test_priority_after_two_losses(self):
        logs,meta=fixture(both=True)
        logs[0][6][2]="6"
        with self.assertRaisesRegex(ValueError,"Priority"):
            read_events(logs,meta)

    def test_attempt_precedes_grant(self):
        logs,meta=fixture()
        logs[3][-3][2]=logs[3][-2][1]="990"
        with self.assertRaisesRegex(ValueError,"hold a grant"):
            read_events(logs,meta)

    def test_timer_mode_mismatch(self):
        logs,meta=fixture()
        logs[4][1][1]="0"
        with self.assertRaisesRegex(ValueError,"Settings"):
            read_events(logs,meta)
