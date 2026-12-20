"""TICKS-17. Transaction-local page reuse on disposable SQLite streams only."""
from contextlib import closing
from hashlib import sha256
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from tick_anchor_store import load, provision
from tick_anchors_report import source, start
from tick_deferred_profile import hashes
from tick_package import recover, stage_batch
from tick_package_profile import clone
from tick_package_report import report
from tick_recovery import connect
from tick_versions import _read_phase, reuse_pages, sealed_view


class SharedPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name)
        journal = start(cls.root, "base", source())
        store = cls.root/"proof.sqlite"
        old = provision(store, journal)
        cls.pending = stage_batch(store, journal, old, (source("4"), source()))
        cls.base = (*journal[:2], store)

    def setUp(self):
        self.files = clone(self.base, self.root/self._testMethodName)

    def test_isolated_scope_and_expired_cursor(self):
        token = reuse_pages.set(True)
        self.addCleanup(reuse_pages.reset, token)
        with closing(connect(self.files[0])) as db, closing(connect(self.base[0])) as other:
            with self.assertRaisesRegex(ValueError, "No active"):
                with _read_phase(db):
                    self.fail("Snapshot without transaction")
            db.execute("BEGIN IMMEDIATE")
            with _read_phase(db) as reader:
                first = reader(db)
                self.assertEqual(next(first), next(reader(db)))
                with self.assertRaisesRegex(ValueError, "foreign"):
                    next(reader(other))
                for sql in ("COMMIT", "ROLLBACK", "UPDATE pages SET hash='-' WHERE seq=1"):
                    with self.assertRaises(sqlite3.DatabaseError):
                        db.execute(sql)
            db.commit()
            db.execute("BEGIN IMMEDIATE")
            with self.assertRaisesRegex(ValueError, "Expired"):
                next(first)
            with self.assertRaisesRegex(ValueError, "Expired"):
                next(reader(db))
            db.rollback()

    def test_corruption_after_each_write_blocks_confirmation(self):
        for index in (1, 2):
            for mode in (False, True):
                files = clone(self.files, self.root/f"damage-{index}-{mode}")

                def corrupt(stage):
                    if stage == f"written_{index}":
                        with closing(connect(files[0])) as db, db:
                            db.execute("UPDATE pages SET hash='-' WHERE seq=2")

                with self.assertRaisesRegex(ValueError, "changed page"):
                    recover(*files, hook=corrupt, defer_verdict=True, shared=mode)
                self.assertFalse(reuse_pages.get())
                self.assertEqual(load(files[2]), self.pending)

    def test_retry_rechecks_end_of_chain(self):
        recover(*self.files, shared=True)
        with closing(connect(self.files[0])) as db, db:
            db.execute("UPDATE head SET hash='-'")
        with self.assertRaisesRegex(ValueError, "inconsistent head"):
            recover(*self.files, shared=True)
        self.assertFalse(reuse_pages.get())

    def test_resealed_wrong_page_is_not_trusted(self):
        with closing(connect(self.files[0])) as db, db:
            rows = db.execute("SELECT seq,body FROM pages ORDER BY seq").fetchall()
            seq, body = rows[-2]
            # Change a reference payload and repair the local chain and head only.
            body = body.replace(",101,", ",102,", 1)
            self.assertNotEqual(body, rows[-2][1])
            rows[-2] = (seq, body)
            chain = ""
            for n, value in rows:
                chain = sha256(f"{chain}|{n}|{value}".encode()).hexdigest().upper()
                if n >= seq:
                    db.execute("UPDATE pages SET body=?,hash=? WHERE seq=?", (value, chain, n))
            db.execute("UPDATE head SET hash=?", (chain,))
        saved = hashes(self.files)
        with self.assertRaisesRegex(ValueError, "Snapshot and journal disagree"):
            recover(*self.files, shared=True)
        self.assertEqual(hashes(self.files), saved)

    def test_two_identical_files_diverge_after_one_is_damaged(self):
        other = clone(self.files, self.root/"peer")
        recover(*other, shared=True)
        with closing(connect(self.files[0])) as db, db:
            db.execute("UPDATE pages SET hash='-' WHERE seq=1")
        with self.assertRaisesRegex(ValueError, "changed page"):
            recover(*self.files, shared=True)
        self.assertEqual(recover(*other, shared=True), "already_confirmed")
        self.assertIsNone(sealed_view(*other[:2], source())[1]["full_ticks"])

    def test_writer_exit_and_new_process(self):
        outcome = report(shared=True)
        self.assertEqual(list(outcome.values()).count("recovered"), 3)
        self.assertEqual(outcome["blocked"], ["MissingPackage", "InvalidPackage", "DifferentBranch"])
        self.assertEqual(outcome["committed"], "already_confirmed")
