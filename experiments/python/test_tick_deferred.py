"""TICKS-16. Preserve safety checks when skipping unused intermediate verdicts."""
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tick_anchor_store import StaleHead, load, provision, transfer
from tick_anchors_report import EDGE, save, source, start
from tick_deferred_profile import hashes, summarize
from tick_intent import _plan
from tick_package import recover, stage_batch
from tick_package_profile import clone
from tick_package_report import report
from tick_recovery import connect
from tick_versions import collect, observe, sealed_view


class DeferredTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.journal = start(self.root, "base", source())
        self.store = self.root/"proof.sqlite"
        self.files = (*self.journal[:2], self.store)
        self.old = provision(self.store, self.journal)
        self.batch = (source("4"), source())
        self.pending = stage_batch(self.store, self.journal, self.old, self.batch)

    def test_interrupted_writer_and_cold_restart(self):
        outcome = report(True)
        self.assertEqual(list(outcome.values()).count("recovered"), 3)
        self.assertEqual(outcome["blocked"], ["MissingPackage", "InvalidPackage", "DifferentBranch"])
        self.assertEqual(outcome["committed"], "already_confirmed")

    def test_equivalent_history_and_replay_after_failure(self):
        results = []
        for mode in (False, True):
            files = clone(self.files, self.root/str(mode))

            def cut(phase):
                if phase == "written_1":
                    raise InterruptedError()

            with self.assertRaises(InterruptedError):
                recover(*files, hook=cut, defer_verdict=mode)
            self.assertEqual(load(files[2]), self.pending)
            self.assertEqual(recover(*files, defer_verdict=mode), "recovered")
            saved = hashes(files)
            self.assertEqual(recover(*files, defer_verdict=mode), "already_confirmed")
            self.assertEqual(hashes(files), saved)
            state, verdict, seals = sealed_view(*files[:2], source())
            self.assertEqual(verdict["confirmed"], EDGE-1)
            self.assertIsNone(verdict["full_ticks"])
            results.append((saved, state.checkpoint(), verdict, seals))
        self.assertEqual(*results)

    def test_invalid_expected_seal_does_not_commit(self):
        plan = _plan(source(), self.old.anchor, self.batch)
        saved = save(self.journal)
        for i in (0, 1):
            boundary = plan[:2]
            boundary[i] = replace(boundary[i], seal=bytes(32))
            with self.assertRaisesRegex(ValueError, "Unexpected reserved"):
                collect(*self.files[:2], self.batch[0], append=True, boundary=boundary)
            self.assertEqual(save(self.journal), saved)

    def test_wrong_local_branch_at_write_boundary(self):
        def change(phase):
            if phase == "before_ticks":
                observe(*self.files[:2], source("2"))

        with self.assertRaisesRegex(ValueError, "Unexpected reserved prefix"):
            recover(*self.files, hook=change, defer_verdict=True)
        self.assertEqual(load(self.store), self.pending)
        self.assertEqual(sealed_view(*self.files[:2], source("2"))[1]["arrivals"], 2)

    def test_in_transaction_write_mismatch_rolls_back(self):
        with closing(connect(self.files[0])) as db, db:
            db.execute("CREATE TRIGGER damage AFTER INSERT ON arrivals BEGIN "
                       "UPDATE arrivals SET body='-' WHERE n=NEW.n; END")
        with self.assertRaisesRegex(ValueError, "Reserved write mismatch"):
            recover(*self.files, defer_verdict=True)
        self.assertEqual(load(self.store), self.pending)
        self.assertEqual(sealed_view(*self.journal)[1]["arrivals"], 1)

    def test_corruption_after_commit_is_caught(self):
        for index in (1, 2):
            for mode in (False, True):
                files = clone(self.files, self.root/f"{index}-{mode}")

                def corrupt(phase):
                    if phase == f"written_{index}":
                        with closing(connect(files[0])) as db, db:
                            db.execute("UPDATE arrivals SET body='-' WHERE n=?", (index+1,))

                with self.assertRaisesRegex(ValueError, "Changed arrival"):
                    recover(*files, hook=corrupt, defer_verdict=mode)
                self.assertEqual(load(files[2]), self.pending)

    def test_generation_changed_before_confirmation(self):
        def switch(phase):
            if phase == "before_confirm":
                transfer(self.store, self.pending)

        with self.assertRaises(StaleHead):
            recover(*self.files, hook=switch, defer_verdict=True)
        self.assertEqual(load(self.store), replace(self.pending, generation=2))
        self.assertEqual(recover(*self.files, defer_verdict=True), "recovered")
        self.assertEqual(load(self.store).anchor, self.pending.pending)

    def test_reduction_is_ratio_of_medians(self):
        def reading(t):
            return dict(wall_ms=t, cpu_ms=0, startup_ms=50, peak=1)
        rows = [dict(prefix=1, times=dict(recover=reading(a), deferred=reading(b)))
                for a, b in ((100, 25), (20, 10), (40, 30))]
        result = summarize(rows)[1]
        self.assertEqual(result["faster_pairs"], 3)
        self.assertEqual(result["reduction_wall_ms"], 37.5)
        self.assertIsNone(result["reduction_cpu_ms"])
