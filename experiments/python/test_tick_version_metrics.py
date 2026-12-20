"""TICKS-10. Synthetic ticks and positions only."""
from contextlib import closing
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from test_tick_late import EDGE, snapshot, tick
from tick_excursions import Position
from tick_recovery import FIRST, LAST, connect
from tick_version_metrics import evaluate_versions
from tick_version_metrics_report import cold_sample, fixture, latest_only
from tick_versions import observe
from tick_witness import resume_checked


class VersionMetricTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name)
        self.base = snapshot([tick(FIRST), tick(EDGE), tick(LAST)])
        self.double = snapshot([tick(FIRST), tick(EDGE), tick(EDGE), tick(LAST)])
        self.peer = replace(self.base, symbol="T", role=1)
        self.main = fixture(folder, "main", self.base)
        self.other = fixture(folder, "other", self.peer)
        resume_checked(*self.other, self.peer)
        observe(*self.other, self.peer)
        self.positions = [Position(k, symbol, "SELL", Decimal(100), Decimal(1), FIRST, stop, 0, 0)
                          for k, symbol, stop in (("before", "S", EDGE), ("hit", "S", EDGE+1),
                                                  ("peer", "T", EDGE+1))]
        self.advisers = {p.key: "one" for p in self.positions}

    def evaluate(self, latest):
        journals = {"S": (*self.main, latest), "T": (*self.other, self.peer)}
        return cold_sample(self.positions, self.advisers, journals)

    def plan(self, src):
        def cut(stage):
            if stage == "planned":
                raise InterruptedError()
        with self.assertRaises(InterruptedError):
            resume_checked(*self.main, src, cut)

    def test_identical_quote_changes_count_but_not_extrema(self):
        resume_checked(*self.main, self.double)
        observe(*self.main, self.base)
        raw = [latest_only(self.positions, (src, self.peer))["records"]["hit"]
               for src in (self.base, self.double)]
        self.assertEqual(raw[0]["points"], raw[1]["points"])
        self.assertEqual([r["observed_ticks"] for r in raw], [2, 3])
        sample = self.evaluate(self.base)
        self.assertEqual(sample["eligible"], ["before", "peer"])
        self.assertEqual(sample["records"]["hit"]["disputed_ms"], [EDGE])
        self.assertEqual(sample["records"]["hit"]["observed_points"]["mae"]["value"], 1)
        self.assertIsNone(sample["records"]["hit"]["points"])
        self.assertEqual([g["eligible"] for g in sample["groups"]], [1, 1])

    def test_missing_body_blocks_all_affected_positions_until_supplied(self):
        self.plan(self.double)
        observe(*self.main, self.base)
        missing = self.evaluate(self.base)
        self.assertEqual(missing["eligible"], ["peer"])
        self.assertEqual(missing["excluded"], {"missing_plan": 2})
        self.assertIsNone(missing["groups"][0]["mae"])
        self.assertIsNone(missing["groups"][0]["mfe"])
        self.assertEqual(missing["groups"][1]["mfe"], Decimal(0))
        observe(*self.main, self.double)
        self.assertEqual(self.evaluate(self.double)["eligible"], ["before", "peer"])
        observe(*self.main, self.base)
        self.assertEqual(self.evaluate(self.base)["eligible"], ["before", "peer"])

    def test_later_evidence_overrides_clean_initial_journal(self):
        resume_checked(*self.main, self.base)
        observe(*self.main, self.base)
        self.assertEqual(len(self.evaluate(self.base)["eligible"]), 3)
        observe(*self.main, self.double)
        observe(*self.main, self.base)
        final = self.evaluate(self.base)
        self.assertEqual(final["coverage"]["S"]["arrivals"], 3)
        self.assertEqual(final["excluded"], {"disputed_ticks": 1})

    def test_known_conflict_during_missing_plan_keeps_both_reasons(self):
        planned = snapshot([tick(FIRST), tick(EDGE, "4"), tick(LAST)])
        self.plan(planned)
        observe(*self.main, self.double)
        sample = self.evaluate(self.double)
        self.assertEqual(sample["coverage"]["S"]["status"], "missing_plan")
        self.assertEqual(sample["excluded"], {"missing_plan": 1, "disputed_ticks": 1})
        self.assertEqual(sample["eligible"], ["peer"])

    def test_stale_latest_or_wrong_assignment_cannot_supply_a_metric(self):
        resume_checked(*self.main, self.base)
        observe(*self.main, self.double)
        for src in (self.base, replace(self.double, assignment="D"*64), self.peer):
            sample = self.evaluate(src)
            self.assertEqual(sample["eligible"], ["peer"])
            self.assertEqual(sample["excluded"], {"blocked_journal": 2})

    def test_rollback_of_one_file_only_disables_its_symbol(self):
        resume_checked(*self.main, self.base)
        observe(*self.main, self.base)
        old = self.main[0].read_bytes()
        observe(*self.main, self.double)
        self.main[0].write_bytes(old)
        self.assertEqual(self.evaluate(self.base)["eligible"], ["peer"])

    def test_corruption_and_missing_files_are_isolated(self):
        resume_checked(*self.main, self.base)
        observe(*self.main, self.double)
        with closing(connect(self.main[0])) as db, db:
            db.execute("UPDATE arrivals SET body='-'")
        self.assertEqual(self.evaluate(self.double)["excluded"], {"blocked_journal": 2})
        absent = self.main[1].with_name("absent.sqlite")
        sample = evaluate_versions(self.positions, self.advisers,
                                   {"S": (self.main[0], absent, self.base)})
        self.assertFalse(absent.exists())
        self.assertEqual(sample["excluded"], {"blocked_journal": 2, "unavailable_stream": 1})
        self.assertEqual(sample["eligible"], [])
