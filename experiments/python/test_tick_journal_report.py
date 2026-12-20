"""Synthetic negative controls for the POC-003 append-only experiment."""
from contextlib import closing
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from tick_journal_report import excursions, pages, parse_rows, read_log, report
from tick_windows import TickWindow


def seed(db):
    db.execute("CREATE TABLE pages(seq INTEGER PRIMARY KEY,body TEXT NOT NULL,hash TEXT NOT NULL)")
    db.execute("CREATE TABLE head(id INTEGER PRIMARY KEY,seq INTEGER,hash TEXT)")
    seal = ""
    for i, body in enumerate(("v1|demo|1|10000", "0|1|250|I|0|-",
                              "0|1|500|I|0|300,100,101,0,6,0,0"), 1):
        seal = sha256(f"{seal}|{i}|{body}".encode()).hexdigest().upper()
        db.execute("INSERT INTO pages VALUES(?,?,?)", (i, body, seal))
    db.execute("INSERT INTO head VALUES(1,3,?)", (seal,))
    db.commit()


class JournalTests(unittest.TestCase):
    def test_continuation_keeps_original_diagnostics_and_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            header = f"start\t{folder.name}\tArchive\t0\t0\tEURUSD\t6414\twatch\n"
            original = folder / "0_0.tsv"
            retry = folder / "0_0.retry1.tsv"
            original.write_text(header + "resume\t1\n", encoding="utf-8")
            retry.write_text(header + "resume\t8\nstop\tpaused\twatch\n", encoding="utf-8")
            (folder/"0_0.done").write_text("paused")
            rows = read_log(folder, 0, 0)
            self.assertEqual([r[1] for r in rows if r[0] == "resume"], ["1", "8"])
            retry.write_text(retry.read_text(encoding="utf-8").replace("EURUSD", "GBPUSD"), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "continuation"):
                read_log(folder, 0, 0)

    def test_bad_chain_or_tail_is_not_accepted(self):
        for sql in ("UPDATE pages SET body='different' WHERE seq=2",
                    "UPDATE pages SET hash='bad' WHERE seq=2",
                    "DELETE FROM pages WHERE seq=2", "DELETE FROM pages WHERE seq=3",
                    "UPDATE head SET seq=4", "DELETE FROM head"):
            with self.subTest(sql=sql), closing(sqlite3.connect(":memory:")) as db:
                seed(db)
                self.assertEqual(len(list(pages(db))), 3)
                db.execute(sql)
                with self.assertRaises(ValueError):
                    list(pages(db))

    def test_worker_exit_before_commit_preserves_old_cursor(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"trial.sqlite"
            with closing(sqlite3.connect(path)) as db:
                db.execute("PRAGMA journal_mode=WAL")
                seed(db)
                before = list(pages(db))
            worker = """import os,sqlite3,sys
db=sqlite3.connect(sys.argv[1])
db.execute("BEGIN IMMEDIATE")
db.execute("INSERT INTO pages VALUES(4,'uncommitted','bad')")
db.execute("UPDATE head SET seq=4")
os._exit(23)
"""
            result = subprocess.run([sys.executable, "-c", worker, str(path)], timeout=15)
            self.assertEqual(result.returncode, 23)
            with closing(sqlite3.connect(path)) as db:
                self.assertEqual(list(pages(db)), before)

    def test_lost_session_does_not_create_new_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            with self.assertRaises(FileNotFoundError):
                report(folder)
            self.assertEqual(list(folder.iterdir()), [])

    def test_empty_group_changed_flags_and_order_survive_reload(self):
        tick = "5,100,101,0,6,0,0"
        changed = "5,100,101,0,2,0,0"
        for a,b in [("-",tick), (tick,"-"), (tick,changed), (tick,tick+";"+tick),
                    (tick+";"+changed, changed+";"+tick)]:
            s = TickWindow(1)
            s.push(1,10,parse_rows(a))
            s = TickWindow.restore(s.checkpoint())
            s.push(1,12,parse_rows(b))
            s = TickWindow.restore(s.checkpoint())
            self.assertEqual(s.confirmed, 4)
            self.assertEqual(len(s.conflicts[5]), 2)

    def test_separate_intervals_and_sides(self):
        rows = parse_rows("1,100,101,0,6,0,0;60001,90,91,0,6,0,0;240001,109,110,0,6,0,0")
        self.assertEqual(excursions(rows, 0, "Archive", 1, Decimal("1")), [(11,0),(20,0)])
        self.assertEqual(excursions(rows, 1, "Archive", 1, Decimal("1")), [(11,0)])
        with self.assertRaises(ValueError):
            parse_rows("1,101,99,0,6,0,0")

    def test_observer_has_no_trading_network_or_market_watch_actions(self):
        for name in ("TickProbe.mq5","TickJournal.mqh","RecordDigest.mqh"):
            code = (Path(__file__).parents[1]/"mql5"/name).read_text(encoding="utf-8")
            self.assertNotRegex(code, r"OrderSend|OrderCheck|CTrade|WebRequest|SocketCreate|#import|SymbolSelect")
