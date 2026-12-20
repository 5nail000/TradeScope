"""WARM-20. Synthetic microsecond clocks and sealed notices for two generations."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from entry_report import match_entries, check_notices
from recover_report import seal


def fixture():
    entries = {r:[] for r in range(10)}
    sql = {r:[] for r in range(10)}
    entries[8].append([8,1,0,0,0,10,12,120,0,0,121,122])
    for g,roles in ((1,(0,3)),(2,range(10))):
        for r in roles:
            seq = 4+int(r==3) if g==1 else 12+r
            times = [1000*g+t for t in (0,10,12,25,30,40,44,45)]
            entries[r].append([r,g,r%2,seq,*times])
            sql[r].append(list(map(str,(seq,r,"enter",g,r%2,r,0,1,10,2,2,2,2,2,2,22))))
    return entries,sql


class AdmissionTests(unittest.TestCase):
    def test_only_accepted_attempts_contribute_to_times(self):
        metrics,tags,probe = match_entries(*fixture())
        self.assertEqual(len(tags),13)
        self.assertEqual(metrics["hold"],dict(n=12,sum_us=228,median_us=19,max_us=19))
        self.assertEqual(metrics["inside_sql"]["sum_us"],120)
        self.assertEqual(metrics["elapsed"]["median_us"],45)
        self.assertEqual(probe,dict(open_us=10,wait_us=108,hold_us=1))

    def test_stale_notice_never_issues_transaction(self):
        for field in (3,8,9):
            entries,sql = fixture()
            entries[8][0][field] = 4
            with self.assertRaisesRegex(ValueError,"Stale connection"):
                match_entries(entries,sql)
        entries,sql = fixture()
        entries[8].pop(0)
        with self.assertRaises(ValueError):
            match_entries(entries,sql)

    def test_bad_owner_generation_slot_sequence_and_double_entry(self):
        for field,value in ((0,3),(1,1),(2,0),(3,47)):
            entries,sql = fixture()
            entries[1][0][field] = value
            with self.assertRaises(ValueError):
                match_entries(entries,sql)
        entries,sql = fixture()
        entries[1].append(entries[1][0])
        with self.assertRaises(ValueError):
            match_entries(entries,sql)

    def test_open_before_gate_and_sql_entirely_inside(self):
        for field,value in ((4,2001),(5,2009),(6,2026),(7,2031),(8,2020),
                            (9,2045),(10,2039),(11,2043)):
            with self.subTest(field=field):
                entries,sql = fixture()
                entries[2][0][field] = value
                with self.assertRaises(ValueError):
                    match_entries(entries,sql)

    def test_sql_stage_totals_match_external_clock(self):
        for field in (8,9,10,15):
            entries,sql = fixture()
            sql[4][0][field] = "99"
            with self.assertRaises(ValueError):
                match_entries(entries,sql)
        entries,sql = fixture()
        sql[4].append(sql[4][0])
        with self.assertRaisesRegex(ValueError,"Unmeasured admission"):
            match_entries(entries,sql)

    def test_forged_refusal_or_any_publication_blocks_report(self):
        _,tags,_ = match_entries(*fixture())
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            def marker(key,value):
                text = seal(f"{'A'*64}:{key}:{value}")+"\r\n"
                (folder/(key+".txt")).write_bytes(text.encode())
            marker("ready_0","1")
            marker("pending_8","1_0_8")
            marker("refused_8","1_0_8:2")
            for tag in tags:
                marker("notice_"+tag,"probe" if tag=="1_0_8" else "1")
            check_notices(folder,tags)
            marker("refused_8","1_0_8:1")
            with self.assertRaises(ValueError):
                check_notices(folder,tags)
            marker("refused_8","1_0_8:2")
            marker("entered_1_0_8","1")
            with self.assertRaisesRegex(ValueError,"False hint"):
                check_notices(folder,tags)

    def test_passive_program_and_shared_dependencies(self):
        for name in ("EntryWarm.mq5","EntryProbe.mqh","RecoverWarm.mq5","SplitGate.mqh",
                     "TailBook.mqh","GrantBook.mqh","PrefetchProbe.mqh","RecordDigest.mqh",
                     "IntegrityGate.mqh","CostTrace.mqh"):
            code = (Path(__file__).parents[1]/"mql5"/name).read_text(encoding="utf-8")
            self.assertNotRegex(code,r"OrderSend|OrderCheck|CTrade|WebRequest|SocketCreate|#import|SymbolSelect")
