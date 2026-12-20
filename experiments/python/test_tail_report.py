"""Synthetic WARM-19 journal timings. Never invokes a terminal."""
from contextlib import closing
from pathlib import Path
import re
import sqlite3
import unittest

from recover_report import seal
from tail_report import audit_marker, reconcile
from test_journal_report import CAT, encode, fixture

MQL = Path(__file__).parents[1]/"mql5"


def traces():
    events = fixture()
    rows, _ = encode(events)
    times = {actor:[] for actor in range(12)}
    windows = {}
    for seq,(op,g,s,r,actor,_,_) in enumerate(events,1):
        fresh = actor<10 or not times[actor]
        base = 0 if fresh else times[actor][-1][0]
        durations = [10 if fresh else 0,1,2,3,4,5,0]
        sample = [seq,actor,op,g,s,r,base,int(fresh),*durations,sum(durations)]
        times[actor].append(list(map(str,sample)))
        if op=="release":
            windows[f"{g}_{s}_{r}"] = 31
    return rows,times,windows


class TailTests(unittest.TestCase):
    def test_connections_and_nonnested_totals(self):
        stats = reconcile(*traces())
        self.assertEqual((stats["opens"],stats["reused"]),(14,35))
        self.assertEqual(stats["total_us"], 14*10+49*15)
        self.assertEqual(stats["total_us"],sum(stats["stage_sums_us"].values()))
        self.assertEqual(stats["reader_open_total_us"],120)
        self.assertEqual(stats["pair_medians_us"]["commit"],10)
        self.assertEqual(stats["pair_sums_us"]["verify"],60)

    def test_no_stale_anchor_or_skipped_full_verification(self):
        for role, index, col, wrong in ((11,0,6,"6"),(11,0,7,"0"),(11,1,6,"5"),
                                        (10,2,6,"0"),(0,1,6,"4"),(0,1,7,"0")):
            with self.subTest(role=role,index=index,col=col):
                rows,times,windows = traces()
                times[role][index][col] = wrong
                with self.assertRaises(ValueError):
                    reconcile(rows,times,windows)

    def test_missing_duplicated_or_substituted_timing(self):
        for col,value in ((0,"1"),(1,"10"),(2,"release"),(3,"1"),(5,"8"),(9,"-1"),(15,"0")):
            with self.subTest(col=col):
                rows,times,windows = traces()
                times[11][0][col] = value
                with self.assertRaises(ValueError):
                    reconcile(rows,times,windows)
        rows,times,windows = traces()
        times[11].pop()
        with self.assertRaises(ValueError):
            reconcile(rows,times,windows)

    def test_pair_must_fit_independent_clock(self):
        rows,times,windows = traces()
        windows["2_0_0"] = 29
        with self.assertRaisesRegex(ValueError,"outside"):
            reconcile(rows,times,windows)

    def test_full_scan_marker_must_match_last_commit(self):
        tip = "E"*64
        raw = seal(f"{CAT.context}:audited:{tip}:123")
        self.assertEqual(audit_marker(raw,CAT.context,tip),123)
        for marker in (raw+"0",seal(f"{CAT.context}:audited:{'D'*64}:123"),
                       seal(f"{CAT.context}:audited:{tip}:-1")):
            with self.assertRaises(ValueError):
                audit_marker(marker,CAT.context,tip)

    def test_actual_schema_prevents_rewrite_delete_and_skips(self):
        source = (MQL/"TailBook.mqh").read_text(encoding="utf-8")
        with closing(sqlite3.connect(":memory:")) as db:
            for ddl in re.findall(r'"(CREATE [^"]+)"',source):
                db.execute(ddl)
            db.execute("INSERT INTO head VALUES(1,0,'h')")
            db.execute("INSERT INTO events VALUES(1,'old')")
            db.execute("UPDATE head SET n=1")
            for sql in ("UPDATE events SET body='bad'", "DELETE FROM events",
                        "INSERT OR REPLACE INTO events VALUES(1,'bad')",
                        "INSERT INTO events VALUES(3,'bad')"):
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute(sql)
            self.assertEqual(db.execute("SELECT * FROM events").fetchall(),[(1,"old")])
            db.execute("INSERT INTO events VALUES(2,'next')")

    def test_passive_variant(self):
        for name in ("TailWarm.mq5","TailBook.mqh"):
            code = (MQL/name).read_text(encoding="utf-8")
            self.assertNotRegex(code,r"OrderSend|OrderCheck|CTrade|WebRequest|SocketCreate|#import|SymbolSelect")
