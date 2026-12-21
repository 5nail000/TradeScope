"""Synthetic inventory, no terminal, one explicitly aligned laboratory clock."""
import unittest
from dataclasses import replace

from history_excursions import attach as closed
from decimal import Decimal as D

from historical_money import Rate
from history_open import attach, contracts, inputs, lesson, prior_snapshot
from history_money import instant
from tick_windows import TickWindow


class OpenTests(unittest.TestCase):
    def setUp(self):
        self.data, self.feeds, self.cut = inputs()

    def model(self):
        return attach(self.data, self.feeds, self.cut)

    def test_open_sell_path_includes_all_cutoff_ticks_without_final_exit(self):
        for corrected in (False, True):
            model = lesson(corrected=corrected)
            path = model["openExcursions"]["301"]["moneyPath"]
            self.assertEqual((path["side"], path["atCutoff"], path["difference"]), ("SELL", -3000, 0))
            self.assertEqual((path["loss"], path["peak"], path["drawdown"]), (5000, 30000, 35000))
            self.assertEqual([e["total"] for e in path["events"]], [0,-200,30000,-1000,-5000,-2000,-3000,-3000])
            self.assertEqual([e["elapsed"] for e in path["events"]], [0,1,5000,7250,7250,10000,10000,10000])
            s = path["summary"]
            low = path["events"][s["lowIndex"]]["quote"]
            self.assertEqual((low["ask"], low["ordinal"]), ("100.50", 1))
            self.assertEqual((s["loss"], s["profit"], s["flat"], s["lossPct"]), (7749,2250,1,"77.5"))
            self.assertIsNone(path["final"])
            self.assertIsNone(s["capturePct"])
            self.assertNotIn("301", model["lossOrder"])

    def test_open_path_swap_before_rollover_gap_and_missing_ticks(self):
        for corrected in (False, True):
            reports = lesson(corrected=corrected)["openExcursions"]
            for pid, issue in (("302","swap_without_rollover"), ("303","partial_group"), ("304","no_ticks")):
                path = reports[pid]["moneyPath"]
                self.assertEqual((path["reason"], path["events"]), (issue, []))
                self.assertTrue(all(path[k] is None for k in ("summary","atCutoff","difference","loss")))
            self.assertEqual(reports["302"]["moneyPath"]["booked"], 275 if corrected else 300)
            self.assertEqual(reports["302"]["reconciliation"]["calculated"], -650)
            self.assertEqual(reports["302"]["points"]["mfe"]["value"], "40")

    def test_open_money_does_not_assume_start_or_overwrite_snapshot(self):
        self.assertEqual(self.model()["openExcursions"]["301"]["moneyPath"]["reason"], "unknown_start")
        report = lesson()["openExcursions"]["305"]
        path = report["moneyPath"]
        self.assertIsNone(report["points"])
        self.assertEqual((path["loss"], path["peak"], path["atCutoff"], path["difference"]), (0,1500,100,100))
        self.assertEqual((report["reconciliation"]["snapshot"],report["reconciliation"]["state"]), (0,"difference"))
        self.assertIsNone(path["summary"]["lowIndex"])

    def test_open_path_needs_rates_before_cutoff_even_for_matching_end_mark(self):
        specs = [replace(s,currency="EUR") for s in contracts(self.data)]
        rate = Rate(instant(self.cut),instant(self.cut+1),"LAB-FX","EUR","USD",D("1"))
        model = attach(self.data,self.feeds,self.cut,specs=specs,rates=[rate],flat_starts={"301"})
        report = model["openExcursions"]["301"]
        self.assertEqual(report["reconciliation"]["state"], "match")
        self.assertEqual(report["moneyPath"]["reason"], "missing_rate")
        self.assertIsNone(report["moneyPath"]["difference"])

    def test_daily_money_paths_cover_closed_positions_only(self):
        model = lesson()
        paths = model["moneyPaths"]
        self.assertEqual(paths.keys(), model["excursions"].keys())
        self.assertFalse(paths.keys() & model["openExcursions"].keys())
        buy = paths["103"]
        low = buy["events"][buy["summary"]["lowIndex"]]
        self.assertEqual((buy["loss"], buy["final"], low["total"]), (2500, 1600, -2500))
        self.assertEqual(low["time"], "2024-01-01 23:59:55.100")
        self.assertEqual(low["quote"]["bid"], "99.75")
        self.assertEqual(paths["102"]["reason"], "partial_group")
        self.assertNotIn("102", model["lossOrder"])
        self.assertEqual(model["lossOrder"][:2], ["101", "103"])

    def test_midnight_inventory_and_swap(self):
        model = lesson()
        self.assertEqual(model["floatingSnapshots"], {"2024-01-01":{"103":600}})
        self.assertEqual(model["accountSnapshots"], {"2024-01-01":{"balance":32300,"equity":32900}})
        adjusted = prior_snapshot(model, "2024-01-01", {"103":("0.6","6.00","-0.50")})
        self.assertEqual(adjusted, {"103":550})

    def test_invalid_prior_snapshot(self):
        model = self.model()
        for obs in [{}, {"103":("1","6","0")}, {"301":("0.6","6","0")}]:
            with self.assertRaises(ValueError):
                prior_snapshot(model,"2024-01-01",obs)
        with self.assertRaises(ValueError):
            prior_snapshot(model,"2024-01-02",{})
        with self.assertRaises(ValueError):
            prior_snapshot(dict(model,synthetic=False),"2024-01-01",{})

    def check_mark(self, pid, specs=None, rates=()):
        model = attach(self.data, self.feeds, self.cut,
                       specs=contracts(self.data) if specs is None else specs, rates=rates)
        return model["openExcursions"][pid]["reconciliation"]

    def test_snapshot_matches_residual_and_swap(self):
        sell, buy = self.check_mark("301"), self.check_mark("302")
        self.assertEqual((sell["state"],sell["calculated"]), ("match",-3000))
        self.assertEqual((buy["lots"],buy["swap"],buy["snapshot"]), ("0.6",-50,-650))
        self.assertEqual((buy["state"],buy["calculated"],buy["difference"]), ("match",-650,0))

    def test_disagree_without_changing_snapshot(self):
        r = self.check_mark("305")
        self.assertEqual((r["state"],r["priceMatch"],r["snapshot"],r["difference"]),
                         ("difference",False,0,100))
        self.data["positions"][0]["profit"] = "-29.99"
        self.data["equity"] = "336.51"
        changed = self.check_mark("301")
        self.assertEqual((changed["state"],changed["priceMatch"],changed["difference"]),
                         ("difference",True,-1))

    def test_same_cents_do_not_hide_price_difference(self):
        self.data["positions"][0]["price_current"] = "100.31"
        r = self.check_mark("301")
        self.assertEqual((r["state"],r["difference"]), ("difference",0))

    def test_missing_data_does_not_confirm_a_zero(self):
        for pid in ("303","304"):
            r = self.check_mark(pid)
            self.assertEqual(r["state"],"unverified_ticks")
            self.assertIsNone(r["difference"])
        self.assertEqual(self.check_mark("301",[])["state"],"missing_spec")
        spec = next(s for s in contracts(self.data) if s.symbol=="OPEN-BUY")
        self.assertEqual(self.check_mark("302",[spec,spec])["state"],"invalid_inputs")
        self.assertEqual(self.check_mark("302",[replace(spec,end=instant(self.cut))])["state"],"missing_spec")

    def test_historical_currency_at_cutoff(self):
        specs = [replace(s,currency="EUR") for s in contracts(self.data)]
        rate = Rate(instant(self.cut),instant(self.cut+1),"LAB-FX","EUR","USD",D("1.2"))
        self.assertEqual(self.check_mark("302",specs)["state"],"missing_rate")
        r = self.check_mark("302",specs,[rate])
        self.assertEqual((r["calculated"],r["difference"],r["rate"]), (-770,-120,"LAB-FX"))

    def test_inclusive_cutoff_no_future(self):
        r = self.model()["openExcursions"]["301"]
        self.assertTrue(r["preliminary"])
        self.assertEqual((r["ageMs"],r["spanMs"]), (0,10000))
        self.assertEqual((r["lastTick"]["ordinal"],r["lastTick"]["ask"]), (1,"100.30"))
        self.assertEqual([x["value"] for x in r["points"].values()], ["50","300"])
        self.assertEqual(len(r["ticks"]),6)
        self.assertTrue(all(t["ms"]<=self.cut for t in r["ticks"]))

    def test_partial_exit_and_age(self):
        r = self.model()["openExcursions"]["302"]
        self.assertEqual(r["ageMs"],250)
        self.assertEqual(r["lastTick"]["bid"],"99.90")
        self.assertEqual([x["value"] for x in r["points"].values()], ["25","40"])

    def test_observed_only_and_empty(self):
        reports = self.model()["openExcursions"]
        r = reports["303"]
        self.assertEqual((r["reason"],r["ageMs"]),("partial_group",10))
        self.assertIsNone(r["points"])
        self.assertEqual(r["observed_points"]["mae"]["value"],"15")
        self.assertEqual(reports["304"]["reason"],"no_ticks")
        self.assertIsNone(reports["304"]["ageMs"])
        self.assertIsNone(reports["304"]["lastTick"])
        self.assertIsNone(reports["305"]["points"])
        self.assertEqual(reports["305"]["price"]["mae"]["value"],"0")

    def test_closed_and_ledger_unchanged(self):
        expected = closed(self.data,self.feeds)
        model = self.model()
        self.assertEqual({k:model[k] for k in expected},expected)
        self.assertFalse(model["excursions"].keys() & model["openExcursions"].keys())
        self.assertEqual((len(model["excursions"]),len(model["openExcursions"])),(6,5))
        self.assertEqual((model["balance"],model["equity"]),(33800,33650))

    def test_invalid_last_pair_and_entry_tie(self):
        feed = self.feeds["OPEN-BUY"]
        for offset,reason in [(0,"boundary_order"), (10000,"invalid_quote")]:
            rows = feed.window.ticks()+[(self.cut-10000+offset,"99.50","99.40","0","6","0","0")]
            window = TickWindow(feed.window.first)
            window.push(window.first,self.cut,sorted(rows))
            self.feeds[feed.symbol] = replace(feed,window=window)
            r = self.model()["openExcursions"]["302"]
            self.assertEqual((r["reason"],r["ageMs"]),(reason,250))
            self.assertIsNone(r["price"])

    def test_uncovered_end_is_not_complete(self):
        feed = self.feeds["OPEN-BUY"]
        window = TickWindow(feed.window.first)
        window.push(window.first,self.cut-1,feed.window.ticks())
        self.feeds[feed.symbol] = replace(feed,window=window)
        r = self.model()["openExcursions"]["302"]
        self.assertEqual(r["reason"],"outside_window")
        self.assertIsNone(r["points"])

    def test_gate_and_clock(self):
        for change in (dict(synthetic=False), dict(sourceClock=None),
                       dict(captured="2024-01-02T12:00:00+01:00")):
            with self.assertRaises(ValueError):
                attach(dict(self.data,**change),self.feeds,self.cut)
        self.data["positions"][0]["price_open"]="90.00"
        with self.assertRaisesRegex(ValueError,"opening prices"):
            self.model()
