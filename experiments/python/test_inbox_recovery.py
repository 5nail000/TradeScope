"""Crash only the short-lived child owning an isolated temporary database."""
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from protocol_lab import Inbox, Principal, accepted, encode, example, parse


CHILD = """
import os
import sys
import protocol_lab as lab

box = lab.Inbox(sys.argv[1])
raw = lab.encode(lab.example())
if sys.argv[2] == "before":
    def trace(sql):
        if sql.startswith("INSERT INTO membership"):
            os._exit(71)
    box.db.set_trace_callback(trace)
else:
    def lost(*args):
        os._exit(72)
    lab.receipt = lost
box.commit(lab.Principal("lab","observer-B"),raw)
"""


def counts(box):
    return [box.db.execute("SELECT COUNT(*) FROM "+t).fetchone()[0]
            for t in ("packets","observations","membership")]


class DurabilityTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.user = Principal("lab","observer-B")

    def test_kill_before_commit_and_after(self):
        for fault, expected in [("before",[0,0,0]), ("after",[1,3,3])]:
            path = self.root / (fault+".sqlite")
            result = subprocess.run([sys.executable,"-c",CHILD,str(path),fault],
                                    cwd=Path(__file__).parent, timeout=20)
            self.assertEqual(result.returncode,71 if fault=="before" else 72)
            with closing(Inbox(path)) as box:
                self.assertEqual(counts(box),expected)
                raw = encode(example())
                self.assertTrue(accepted(raw,200,box.commit(self.user,raw)))
                self.assertEqual(counts(box),[1,3,3])
                self.assertEqual(box.db.execute("PRAGMA integrity_check").fetchone(),("ok",))

    def test_restore_and_replay_outstanding_tail(self):
        backup = self.root/"backup.sqlite"
        later = example()
        later.update(packet="second",session="run-2")
        with closing(Inbox(self.root/"source.sqlite")) as box:
            box.commit(self.user,encode(example()))
            with closing(sqlite3.connect(backup)) as target:
                box.db.backup(target)
            box.commit(self.user,encode(later))
            self.assertEqual(counts(box),[2,6,6])
        with closing(Inbox(backup)) as restored:
            self.assertEqual(counts(restored),[1,3,3])
            # Known tail lies outside the backup. Its gap remains explicit after replay.
            restored.commit(self.user,encode(example()))
            restored.commit(self.user,encode(later))
            self.assertEqual(counts(restored),[2,6,6])
            kinds = [json.loads(body)["kind"] for body, in restored.db.execute("SELECT body FROM observations")]
            self.assertEqual(kinds.count("gap"),2)

    def test_published_example_and_receipt(self):
        path = Path(__file__).resolve().parents[2]/"docs/specification/09-event-protocol.md"
        request, response = re.findall(r"~~~json\n(.*?)\n~~~",path.read_text(encoding="utf-8"),re.S)
        raw = encode(parse(request.encode()))
        self.assertEqual(raw, encode(example()))
        with closing(Inbox(":memory:")) as box:
            self.assertEqual(box.commit(self.user,raw),response.encode())
            self.assertTrue(accepted(raw,200,response.encode()))
