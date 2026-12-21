"""HISTORY-53. Synthetic archive to the same day.html shipped in the offline lab."""
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from archive_lab import Archive, Controls, Read
from history_archive import (ORIGIN, SCOPE, START, STOP, checked_day, compare_days, lessons,
                             prior_reports, read_entries, reference, snapshot)
from history_lab import build, documents, page
import history_open
from history_money import measure as money_path
from history_projection import Projection
from overview_lab import operations
from tick_windows import TickWindow


class HistoryArchiveTests(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.controls = Controls()
        self.archive = Archive(self.root/"archive.db", self.controls)
        self.addCleanup(self.archive.close)
        self.path = self.root/"reports.db"
        self.projection = Projection(self.path)
        self.addCleanup(lambda: self.projection.close())
        self.model = history_open.lesson()
        self.entries = read_entries()
        self.controls.record(SCOPE, ORIGIN, STOP, 1, "lab-register", reference())

    def ingest(self, entries):
        return self.archive.verify(SCOPE, ORIGIN, STOP, Read("a", entries), Read("b", entries[::-1]))

    def view(self):
        return snapshot(self.archive, self.projection)

    def render(self):
        return page(checked_day(self.model, self.archive, self.projection))

    def test_duplicate_import_keeps_same_verified_page(self):
        uid, status = self.ingest(self.entries)
        self.assertEqual(status, "verified_archive")
        first = self.view()
        html = self.render()
        original, corrected = lessons()
        files = documents()
        self.assertEqual(page(original), files["day.html"])
        self.assertEqual(page(corrected), files["day-corrected.html"])
        original["archiveDay"].pop("comparison")
        self.assertEqual(html, page(original))
        self.assertIn(first["snapshot_id"], html)
        self.assertEqual(self.ingest((*self.entries[::-1], self.entries[0])), (uid, status))
        self.assertEqual(self.view(), first)
        self.assertEqual(self.render(), html)
        result = first["account"]
        self.assertEqual((result["operations"], result["posted"], result["floating_change"],
                          result["contribution"]), (7, "15.00", "-7.50", "7.50"))
        self.assertEqual(first["until_ms"], STOP)

    def test_archive_evidence_keeps_existing_group_directory(self):
        self.ingest(self.entries)
        original = page(dict(self.model, previewOpen=False, previewDay=True))
        key = next(line for line in original.splitlines() if line.startswith("const settingsKey="))
        self.assertIn(key, self.render())

    def test_funding_and_unknown_opening(self):
        for model, expected in zip(lessons(), (23800, 23775), strict=True):
            today = model["archiveDay"]
            prior, both = today["periods"]
            self.assertEqual((prior["booked"], prior["after"]), (22300, 600))
            self.assertEqual((both["booked"], both["after"]), (expected, -150))
            self.assertEqual(both["versions"], prior["versions"] + today["versions"])
            self.assertEqual([len(p["versions"]) for p in (prior, today, both)], [12, 7, 19])
            self.assertEqual(today["funds"], [])
            for period in (prior, both):
                self.assertEqual(period["funds"], [["2024-01-01 09:59:59.000", 10000]])
                self.assertNotIn("9", dict(period["versions"]))
                self.assertEqual(period["reason"], "missing_opening_mark")
                self.assertIsNone(period["value"])
                self.assertIsNone(period["change"])

    def test_historical_excursion_excludes_later_best_tick(self):
        for model in lessons():
            prior = model["archiveDay"]["periods"][0]["openExcursions"]["103"]
            self.assertTrue(prior["preliminary"])
            self.assertEqual((prior["side"], prior["quality"], prior["ageMs"]), ("BUY", "complete", 2000))
            self.assertEqual([tick["bid"] for tick in prior["ticks"]], ["99.75", "100.10"])
            self.assertEqual(prior["points"]["mae"], {"index":0, "value":"25"})
            self.assertEqual(prior["points"]["mfe"], {"index":1, "value":"10"})
            self.assertEqual(model["excursions"]["103"]["points"]["mfe"]["value"], "40")

    def test_open_path_reprices_remainder_without_closing_it(self):
        for model in lessons():
            path = model["archiveDay"]["periods"][0]["openExcursions"]["103"]["moneyPath"]
            self.assertTrue(path["preliminary"])
            self.assertIsNone(path["final"])
            self.assertEqual((path["loss"], path["drawdown"], path["peak"]), (2500, 2500, 1000))
            self.assertEqual((path["booked"], path["atCutoff"], path["difference"]), (400, 1000, 0))
            self.assertEqual([(e["kind"], e["elapsed"], e["lots"], e["booked"], e["floating"], e["total"])
                              for e in path["events"]], [
                ("entry", 0, "1", 0, 0, 0), ("tick", 100, "1", 0, -2500, -2500),
                ("tick", 2999, "1", 0, 1000, 1000), ("partial", 3000, "0.6", 400, 600, 1000),
                ("cutoff", 4999, "0.6", 400, 600, 1000)])
            self.assertEqual(path["events"][-1]["quote"]["ms"], START-2001)
            s = path["summary"]
            self.assertEqual((s["loss"], s["profit"], s["flat"], s["lossPct"]), (2899, 2000, 100, "58.0"))
            self.assertEqual((s["lowIndex"], s["peakIndex"]), (1, 2))
            self.assertTrue(all(s[k] is None for k in ("capturePct", "giveback", "peakToClose", "lowToClose")))
            self.assertEqual(model["moneyPaths"]["103"]["final"], 1600)

    def test_prior_path_rejects_wrong_fills_and_cutoff(self):
        data, feeds, _ = history_open.inputs()
        report = prior_reports(self.model, data, feeds)["103"]
        for when in (None, START, START-2):
            with self.subTest(when=when), self.assertRaisesRegex(ValueError, "cutoff"):
                money_path([], report, [], (), True, cutoff=when)
        with self.assertRaisesRegex(ValueError, "cutoff"):
            money_path([], dict(report, ticks=[dict(ms=START)]), [], (), True, cutoff=START-1)
        entry, partial, _ = [r for r in self.model["rows"] if r[3] == "103"]
        entry[10], partial[10] = "2", "1.4"  # Same remainder, twice the risk before the exit.
        with self.assertRaisesRegex(ValueError, "Prior fill"):
            prior_reports(self.model, data, feeds)

    def test_missing_valuation_preserves_prices_and_ledger(self):
        data, feeds, _ = history_open.inputs()
        with patch.object(history_open, "contracts", return_value=[]):
            report = prior_reports(self.model, data, feeds)["103"]
        self.assertEqual(report["points"]["mae"]["value"], "25")
        path = report["moneyPath"]
        self.assertEqual((path["reason"], path["booked"], path["events"]), ("missing_spec", 400, []))
        self.assertTrue(all(path[k] is None for k in ("loss", "summary", "atCutoff", "difference")))

    def test_cutoff_ties_and_gap_only_affect_their_own_window(self):
        data, feeds, _ = history_open.inputs()
        source = feeds["LAB-BUY"]
        at = START-5000
        ticks = [(ms, bid, ask, "0", "6", "0", "0") for ms, bid, ask in (
            (at+1, "99.95", "99.97"), (START-1, "100.10", "100.12"),
            (START-1, "100.15", "100.17"), (START, "103.00", "103.02"))]
        def report(gap, point=source.point):
            window = TickWindow(at)
            window.push(at, START, ticks, partial_ms=gap)
            feed = replace(source, window=window, point=point)
            return prior_reports(self.model, data, {"LAB-BUY":feed})["103"]
        r = report(START)
        self.assertEqual((r["ageMs"], r["lastTick"]["ordinal"], len(r["ticks"])), (0, 1, 3))
        self.assertEqual(r["points"]["mfe"], {"index":2, "value":"15"})
        money = r["moneyPath"]
        self.assertEqual((money["atCutoff"], money["difference"]), (1300, 300))
        self.assertEqual(money["events"][-1]["quote"]["ordinal"], 1)
        self.assertEqual(self.model["floatingSnapshots"]["2024-01-01"]["103"], 600)
        partial = report(START-1)
        self.assertEqual(partial["reason"], "partial_group")
        self.assertEqual(partial["moneyPath"]["reason"], "partial_group")
        self.assertIsNone(partial["moneyPath"]["difference"])
        self.assertIsNone(partial["points"])
        self.assertIsNone(partial["price"])
        self.assertEqual(partial["observed_points"]["mfe"]["value"], "15")
        no_point = report(None, None)
        self.assertIsNone(no_point["points"])
        self.assertEqual(no_point["moneyPath"]["atCutoff"], 1300)
        self.assertEqual(no_point["price"]["mfe"]["value"], "0.15")
        missing = prior_reports(self.model, data, {})["103"]
        self.assertEqual(missing["reason"], "unavailable_stream")
        self.assertEqual(missing["moneyPath"]["reason"], "unavailable_stream")
        self.assertIsNone(missing["ageMs"])

    def test_funding_time_count_and_value_checked_separately(self):
        self.ingest(self.entries)
        ts, amount = self.model["funds"][0]
        for flows in ([], [[ts, amount+1]], [["2024-01-01 09:59:59.001", amount]],
                      [[ts, amount//2], [ts, amount//2]]):
            with self.subTest(flows=flows), self.assertRaisesRegex(ValueError, "Funding"):
                checked_day(dict(self.model, funds=flows), self.archive, self.projection)

    def test_prior_postings_and_absent_boundary_checked_before_build(self):
        self.ingest(self.entries)
        with self.assertRaisesRegex(ValueError, "Unexpected opening"):
            checked_day(dict(self.model, accountSnapshots={"2023-12-31": {"balance":0, "equity":0}}),
                        self.archive, self.projection)
        self.model["rows"][0][13] -= 1
        self.model["rows"][0][14] += 1
        with self.assertRaisesRegex(ValueError, "Day postings"):
            self.render()

    def test_correction_reopens_coverage_and_preserves_snapshot(self):
        self.ingest(self.entries)
        old = self.view()
        correction = replace(next(e for e in self.entries if e.ticket == "13020"),
                             revision=1, commission=-125)
        self.controls.record(SCOPE, ORIGIN, STOP, 2, "lab-register", (*reference(), correction))
        gap = self.view()
        self.assertEqual(gap["gaps"], [[ORIGIN, STOP]])
        self.assertEqual(gap["account"]["floating_change"], "-7.50")
        for field in ("operations", "posted", "contribution"):
            self.assertIsNone(gap["account"][field])
        self.assertIsNone(operations(self.projection, "LAB", gap["snapshot_id"])["rows"])
        with self.assertRaisesRegex(ValueError, "unverified"):
            self.render()
        self.assertEqual(self.ingest((correction, *self.entries))[1], "verified_archive")
        new = self.view()
        self.assertNotEqual(new["snapshot_id"], old["snapshot_id"])
        with self.assertRaisesRegex(ValueError, "Day postings"):
            self.render()  # The original lesson must not receive a revised verification label.
        self.projection.close()
        self.projection = Projection(self.path)
        for view, rev, fee, net, value in ((old, 0, "-1.00", "15.00", "7.50"),
                                          (new, 1, "-1.25", "14.75", "7.25")):
            saved = self.projection.saved(view["snapshot_id"])["account"]
            self.assertEqual((saved["posted"], saved["contribution"]), (net, value))
            rows = operations(self.projection, "LAB", view["snapshot_id"], selected=False)["rows"]
            self.assertEqual(len(rows), 7)
            row = next(r for r in rows if r["ticket"] == "13020")
            self.assertEqual((row["revision"], row["components"]["commission"]), (rev, fee))

    def test_two_matching_reads_missing_zero_deal_block_build(self):
        incomplete = tuple(e for e in self.entries if e.ticket != "13010")
        with patch("history_archive.read_entries", return_value=incomplete):
            with self.assertRaisesRegex(ValueError, "unverified"):
                documents()

    def test_same_net_cannot_hide_component_or_timestamp_changes(self):
        self.ingest(self.entries)
        row = next(r for r in self.model["rows"] if r[1] == "13020")
        row[12] += 1
        row[13] -= 1
        with self.assertRaisesRegex(ValueError, "Day postings"):
            self.render()
        row[12] -= 1
        row[13] += 1
        row[0] = "2024-01-02 11:59:50.001"
        with self.assertRaisesRegex(ValueError, "Day postings"):
            self.render()

    def test_equal_change_does_not_excuse_unmatched_marks(self):
        self.ingest(self.entries)
        self.model["positions"][0][7] += 1
        self.model["positions"][1][7] -= 1
        with self.assertRaisesRegex(ValueError, "inventory"):
            self.render()

    def test_corrected_export_preserves_identity_and_rebuilds_drawdown(self):
        original, corrected = lessons()
        comparison = corrected["archiveDay"]["comparison"]
        self.assertNotEqual(comparison["original"]["snapshot"], comparison["corrected"]["snapshot"])
        self.assertEqual(comparison["delta"], -25)
        self.assertEqual((corrected["balance"], corrected["equity"]), (33775, 33625))
        self.assertEqual(original["positions"], corrected["positions"])
        self.assertEqual(original["timing"], corrected["timing"])
        self.assertEqual(original["dayDrawdown"]["observed"]["balance"], 100)
        self.assertEqual(corrected["dayDrawdown"]["observed"]["balance"], 125)
        self.assertEqual(corrected["dayDrawdown"]["observed"]["equity"], 33200)
        self.assertEqual([r for r in corrected["archiveDay"]["versions"] if r[1]], [["13020", 1]])

    def test_stale_account_inputs_abort_before_writing_either_page(self):
        original, corrected = lessons()
        target = self.root/"day.html"
        target.write_text("previous", encoding="utf-8")
        for key in ("balance", "equity"):
            with self.subTest(key=key), patch("history_lab.OUT", self.root), patch.object(
                    history_open, "lesson", side_effect=[original, dict(corrected, **{key:original[key]})]):
                with self.assertRaisesRegex(ValueError, "account changes"):
                    build()
                self.assertEqual(target.read_text(encoding="utf-8"), "previous")
                self.assertFalse((self.root/"day-corrected.html").exists())
                self.assertFalse((self.root/"index.html").exists())

    def test_stale_interior_equity_sample_rejected_despite_matching_endpoints(self):
        original, corrected = lessons()
        samples = corrected["dayDrawdown"]["points"]
        samples[5]["equity"] = original["dayDrawdown"]["points"][5]["equity"]
        with self.assertRaisesRegex(ValueError, "Account observations"):
            compare_days(original, corrected)
