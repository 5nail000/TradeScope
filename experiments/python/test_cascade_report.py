"""Synthetic negative controls for WARM-11. No terminal or private files."""
from contextlib import closing
from pathlib import Path
import sqlite3
import unittest

from cascade_report import FAULT, verify, verify_history
from test_recover_report import fixture as previous


def fixture(mode):
    _,primary,backup,attempts=previous(1)
    primary[-1]=("fault_primary",1200,1,-1,-1,0)
    first=backup[:3]
    if mode>=2:
        first.append(("commit",1310,2,-1,-1,0))
    if mode in (3,4):
        first.append(("rotate",1320,2,-1,-1,3))
    if mode==3:
        first.extend([backup[4],("grant",4250,2,0,0,0)])
    fault=4500 if mode==3 else 1350
    first.append((FAULT[mode],fault,2,-1,-1,0))
    g=2 if mode<2 else 3
    final=[backup[0],("acquired",fault+50,g-1,-1,-1,0)]
    if mode==4:
        final.extend([("blocked",1420,2,-1,-1,0),("halt",7500,0,-1,-1,0)])
        return mode,primary,first,final,{k:a for k,a in attempts.items() if k[0]==1}
    if mode==3:
        final.append(("discard",fault+60,2,0,0,2))
    if mode in (5,6):
        final.append(("prefix",fault+60,2,-1,-1,mode-4))
    final.extend([("commit",fault+70,g,-1,-1,0), ("rotate",fault+80,g,-1,-1,2 if mode==3 else 3)])
    final.extend((e[0],e[1],g,*e[3:]) for e in backup[5 if mode==3 else 4:])
    attempts={(g if old==2 else old,r):a for (old,r),a in attempts.items()}
    if mode==3:
        attempts[2,0]=dict(slot=0,enter=4260,read=4300,decision=4350,leave=4400,status="candidate",ticks=2)
    return mode,primary,first,final,attempts


def database(db,mode):
    db.execute("CREATE TABLE epochs(g,owner,ctx)")
    db.execute("CREATE TABLE gaps(g,prior,slot0,slot1)")
    db.execute("INSERT INTO epochs VALUES(1,10,'session')")
    db.execute("INSERT INTO epochs VALUES(2,?,'session')",(12 if mode<2 else 11,))
    db.execute("INSERT INTO gaps VALUES(2,1,3,8)")
    if mode in (2,3,5,6):
        db.execute("INSERT INTO epochs VALUES(3,12,'session')")
        db.execute("INSERT INTO gaps VALUES(3,2,?,-1)",(0 if mode==3 else -1,))


class CascadeTests(unittest.TestCase):
    def test_controlled_outcomes(self):
        for mode in range(len(FAULT)):
            with self.subTest(mode=mode), closing(sqlite3.connect(":memory:")) as db:
                database(db,mode)
                verify_history(db,mode,"session")
                result=verify(*fixture(mode))
                self.assertEqual(result["accepted"],0 if mode==4 else 10)
                self.assertEqual(result["discarded_candidate"],2 if mode==3 else 0)

    def test_corrupt_or_unpaired_rows(self):
        for sql in ("DELETE FROM gaps WHERE g=2", "DELETE FROM epochs WHERE g=3",
                    "UPDATE epochs SET owner=12 WHERE g=2", "UPDATE epochs SET ctx='other'",
                    "UPDATE gaps SET prior=0", "UPDATE gaps SET slot0=-1 WHERE g=3",
                    "INSERT INTO gaps VALUES(4,3,-1,-1)"):
            with self.subTest(sql=sql), closing(sqlite3.connect(":memory:")) as db:
                database(db,3)
                db.execute(sql)
                with self.assertRaises(ValueError):
                    verify_history(db,3,"session")

    def test_cannot_reuse_old_epoch_or_expose_uncommitted_state(self):
        for mode in range(len(FAULT)):
            args=fixture(mode)
            args[3][1]=("acquired",args[3][1][1],2 if mode<2 else 1,-1,-1,0)
            with self.assertRaises(ValueError):
                verify(*args)

    def test_only_the_observed_prefix_is_allowed(self):
        for mode in (5,6):
            args=fixture(mode)
            args[3][2]=("prefix",1410,2,-1,-1,7-mode)
            with self.assertRaisesRegex(ValueError,"prefix"):
                verify(*args)

    def test_reject_stale_candidate_and_early_ack(self):
        args=fixture(3)
        args[3][2]=("accept",4560,2,0,0,2)
        with self.assertRaises(ValueError):
            verify(*args)
        args=fixture(3)
        args[-1][2,0]["leave"]=4510
        with self.assertRaises(ValueError):
            verify(*args)
        args=fixture(3)
        args[-1][3,0]["leave"]=5720
        with self.assertRaises(ValueError):
            verify(*args)

    def test_no_new_work_on_broken_marker(self):
        args=fixture(4)
        args[3].insert(-1,("grant",7300,3,0,0,0))
        with self.assertRaises(ValueError):
            verify(*args)

    def test_lost_primary_and_reserve_are_ordered(self):
        args=fixture(1)
        args[2][2]=("acquired",1100,1,-1,-1,0)
        with self.assertRaises(ValueError):
            verify(*args)
        args=fixture(2)
        args[3][1]=("acquired",1330,2,-1,-1,0)
        with self.assertRaises(ValueError):
            verify(*args)

    def test_isolated_lab_sources(self):
        for name in ("CascadeWarm.mq5","CascadeCoordinator.mqh","RecoverWarm.mq5","RecordDigest.mqh"):
            code=(Path(__file__).parents[1]/"mql5"/name).read_text(encoding="utf-8")
            self.assertNotRegex(code,r"OrderSend|OrderCheck|CTrade|WebRequest|SocketCreate|#import|SymbolSelect")
