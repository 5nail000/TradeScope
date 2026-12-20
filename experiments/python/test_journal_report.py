"""Synthetic journal. Build independent sealed rows, including validly resealed faults."""
from pathlib import Path
import unittest

from grant_journal import Catalog, PRIORITIES
from journal_report import ledger
from recover_report import seal
from verdict_recovery import digest

CAT = Catalog("C"*64,tuple(f"S{r}" for r in range(10)),(2,)*10,
              tuple(digest(bytes([r])) for r in range(10)))


def fixture():
    actions = [
        ["open",1,-1,-1,10,0,"-"], ["grant",1,0,0,10,2,"-"], ["grant",1,1,3,10,3,"-"],
        ["enter",1,1,3,3,3,"-"], ["enter",1,0,0,0,2,"-"],
        ["verdict",1,0,0,10,2,CAT.hashes[0]], ["open",2,-1,-1,11,0,"-"],
        ["retire",1,0,0,11,2,"-"], ["retire",1,1,3,11,3,"-"]]
    for i,r in enumerate(sorted(range(10),key=lambda r:(PRIORITIES[r],r))):
        s, token = i%2, len(actions)+1
        actions.extend([["grant",2,s,r,11,token,"-"],["enter",2,s,r,r,token,"-"],
                        ["verdict",2,s,r,11,token,CAT.hashes[r]],["release",2,s,r,11,token,"-"]])
    return actions


def encode(actions):
    tip = CAT.context
    rows = []
    for seq, action in enumerate(actions,1):
        message = seal(":".join(map(str,[CAT.context,seq,tip,*action])))
        rows.append((seq,message))
        tip = digest(message.encode("ascii"))
    return rows, [(1,len(rows),tip)]


class JournalReportTests(unittest.TestCase):
    def test_correct_handoff(self):
        dispatch = ledger(*encode(fixture()),CAT)
        self.assertEqual(dispatch[10][-1],("verdict",1,0,0))
        self.assertEqual(len(dispatch[11]),20)

    def test_bad_chain_or_missing_tail(self):
        rows,head = encode(fixture())
        for data,tip in ((rows[:-1],head),(rows,[]),(rows[1:],head),
                         ([(1,rows[0][1]+"x")]+rows[1:],head)):
            with self.assertRaises(ValueError):
                ledger(data,tip,CAT)

    def test_resealed_stale_slot_role_actor_or_hash(self):
        for index,field,value in ((3,4,0),(5,5,3),(5,6,CAT.hashes[1]),(6,4,10),
                                  (7,1,2),(8,3,0),(9,3,8),(10,5,2),(11,4,10),
                                  (12,0,"retire"),(48,5,10)):
            with self.subTest(index=index,field=field):
                actions = fixture()
                actions[index][field] = value
                with self.assertRaises(ValueError):
                    ledger(*encode(actions),CAT)

    def test_no_readiness_or_regrant_before_fresh_verdict(self):
        for index in (5,10,11):
            actions = fixture()
            actions[index][0] = "release"
            actions[index][6] = "-"
            with self.assertRaises(ValueError):
                ledger(*encode(actions),CAT)

    def test_no_trading_network_or_symbol_changes(self):
        for name in ("JournalWarm.mq5","GrantBook.mqh","RecoverWarm.mq5","SplitGate.mqh",
                     "PrefetchProbe.mqh","RecordDigest.mqh","IntegrityGate.mqh","CostTrace.mqh"):
            code = (Path(__file__).parents[1]/"mql5"/name).read_text(encoding="utf-8")
            self.assertNotRegex(code,r"OrderSend|OrderCheck|CTrade|WebRequest|SocketCreate|#import|SymbolSelect")
