"""TICKS-14. Only temporary synthetic inputs."""
from contextlib import closing
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tick_anchor_store import StaleHead, load, provision, transfer
from tick_anchors import DifferentBranch
from tick_anchors_report import save, source, start
from tick_package import InvalidPackage, MissingPackage, pack, recover, stage_batch, unpack
from tick_package_report import report
from tick_recovery import connect
from tick_versions import observe, sealed_view


class PackageTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name)
        self.journal = start(folder, "local", source())
        self.store = folder/"proof.sqlite"
        self.files = (*self.journal[:2], self.store)
        self.old = provision(self.store, self.journal)
        self.batch = (source("4"), source())

    def stage(self):
        return stage_batch(self.store, self.journal, self.old, self.batch)

    def test_independent_interpreters(self):
        cases = report()
        self.assertEqual(list(cases.values()).count("recovered"), 3)
        self.assertEqual(cases["blocked"], ["MissingPackage", "InvalidPackage", "DifferentBranch"])
        self.assertEqual(cases["committed"], "already_confirmed")

    def test_unavailable_packet_not_recreated_by_retry(self):
        reserved = self.stage()
        self.assertEqual(self.stage(), reserved)
        with closing(connect(self.store)) as db, db:
            db.execute("DELETE FROM package")
        with self.assertRaises(MissingPackage):
            self.stage()
        self.assertEqual(load(self.store), reserved)

    def test_repeated_failure_and_transfer(self):
        pending = self.stage()

        def cut(stage):
            if stage == "written_1":
                raise InterruptedError()

        def handoff(stage):
            if stage == "before_confirm":
                transfer(self.store, pending)

        with self.assertRaises(InterruptedError):
            recover(*self.files, hook=cut)
        with self.assertRaises(StaleHead):
            recover(*self.files, hook=handoff)
        self.assertEqual(recover(*self.files), "recovered")
        self.assertEqual(load(self.store).generation, 2)
        self.assertEqual(load(self.store).anchor, pending.pending)
        self.assertEqual(sealed_view(*self.journal)[1]["arrivals"], 3)

    def test_second_batch_and_stale_packet(self):
        self.stage()
        recover(*self.files)
        completed = load(self.store)
        second = stage_batch(self.store, self.journal, completed, self.batch)
        self.assertEqual(second.pending.count, 5)
        with closing(connect(self.store)) as db, db:
            db.execute("UPDATE package SET body=?", (pack(source(), 1, self.batch),))
        with self.assertRaises(DifferentBranch):
            recover(*self.files)
        self.assertEqual(load(self.store), second)
        with closing(connect(self.store)) as db, db:
            db.execute("UPDATE package SET body=?", (pack(source(), 3, self.batch),))
        self.assertEqual(recover(*self.files), "recovered")
        self.assertEqual(load(self.store).anchor, second.pending)

    def test_non_returning_last_quote(self):
        final = source("2")
        pending = stage_batch(self.store, self.journal, self.old, (source("4"), final))
        self.assertEqual(recover(*self.files), "recovered")
        self.assertEqual(recover(*self.files), "already_confirmed")
        self.assertEqual(load(self.store).anchor, pending.pending)
        self.assertEqual(len(sealed_view(*self.journal[:2], final)[1]["conflicts"]), 1)

    def test_wrong_binding_and_changed_local_prefix(self):
        pending = self.stage()
        saved = save(self.journal)
        for base in (replace(source(), symbol="T"), replace(source(), assignment="B"*64)):
            with closing(connect(self.store)) as db, db:
                db.execute("UPDATE package SET body=?", (pack(base, 1, self.batch),))
            with self.assertRaises(DifferentBranch):
                recover(*self.files)
            self.assertEqual(save(self.journal), saved)
        with closing(connect(self.store)) as db, db:
            db.execute("UPDATE package SET body=?", (pack(source(), 1, self.batch),))
        observe(*self.journal[:2], source("2"))
        saved = save(self.journal)
        with self.assertRaises(ValueError):
            recover(*self.files)
        self.assertEqual(save(self.journal), saved)
        self.assertEqual(load(self.store), pending)

    def test_retry_after_rollback_cannot_claim_success(self):
        saved = save(self.journal)
        pending = self.stage()
        recover(*self.files)
        for p, b in zip(self.journal[:2], saved):
            p.write_bytes(b)
        with self.assertRaises(ValueError):
            recover(*self.files)
        self.assertEqual(load(self.store).anchor, pending.pending)
        self.assertEqual(save(self.journal), saved)

    def test_reject_bad_envelope_even_with_digest(self):
        for body in (b"[]", b"null", b"[1,0,1,1,0,[]]", b'[1,0,"S","x",1,["bad"]]',
                     b'[1,0,"S","x",1,[]]', b'[1,0,"S","x",true,["-"]]'):
            with self.assertRaises(InvalidPackage):
                unpack(sha256(body).digest() + body)
