"""Synthetic v2 only. Independent expectations in integer display cents."""
from dataclasses import replace
from decimal import Decimal as D
import unittest

from historical_money import Rate
from history_excursions import attach as prices
from history_money import attach, inputs, instant, open_path, rollover_inputs
from history_open import open_excursion


class HistoryMoney(unittest.TestCase):
    def setUp(self):
        self.data, self.feeds, self.specs, self.starts = inputs()

    def model(self, rates=()):
        return attach(self.data, self.feeds, self.specs, rates, flat_starts=self.starts)

    def test_sell_matches_test_mae_001(self):
        report = self.model()["moneyPaths"]["101"]
        self.assertEqual([x["total"] for x in report["events"]], [0,-200,30000,-1000,-5000,12000,12000])
        self.assertEqual([x["elapsed"] for x in report["events"]], [0,1,5000,7250,7250,10000,10001])
        self.assertEqual([x["quote"]["ordinal"] for x in report["events"][3:5]], [0,1])
        self.assertEqual((report["loss"],report["peak"],report["drawdown"]), (5000,30000,35000))

    def test_winners_order_uses_loss_not_drawdown_or_profit(self):
        model = self.model()
        paths = model["moneyPaths"]
        rows = [pid for pid in model["lossOrder"] if paths[pid]["final"]>0]
        self.assertEqual(rows, ["212","210","208","101","207","206","103","203","202","201"])
        self.assertEqual({pid for pid,r in paths.items() if r["final"]>0 and pid not in rows},
                         {"102","213","214"})
        self.assertEqual(paths["212"]["loss"],24000)
        self.assertGreater(paths["101"]["drawdown"],paths["212"]["drawdown"])
        self.assertIsNone(paths["201"]["summary"]["lowIndex"])
        self.data["deals"].reverse()
        self.assertEqual(model["lossOrder"],self.model()["lossOrder"])

    def test_rank_before_rounding_to_cents(self):
        # A sub-cent difference must override the tie-break by numeric ID.
        self.specs = [replace(s,contract=D("100.001")) if s.symbol=="LAB-RANGE" else s
                      for s in self.specs]
        model = self.model()
        self.assertEqual(model["moneyPaths"]["207"]["loss"],model["moneyPaths"]["101"]["loss"])
        self.assertLess(model["lossOrder"].index("207"),model["lossOrder"].index("101"))

    def test_sell_time_and_capture_reconcile_to_path(self):
        r = self.model()["moneyPaths"]["101"]
        s = r["summary"]
        self.assertEqual((s["duration"],s["loss"],s["profit"],s["flat"]), (10001,7749,2251,1))
        self.assertEqual((s["lossPct"],s["longest"],s["belowPeak"]), ("77.5",4999,7750))
        self.assertEqual((s["recovery"],s["recovered"]), (4999,2))
        self.assertEqual((s["longestStart"],s["longestEnd"]), (1,2))
        self.assertEqual(r["events"][s["longestEnd"]]["elapsed"]-
                         r["events"][s["longestStart"]]["elapsed"],s["longest"])
        self.assertEqual(r["events"][s["recoveryIndex"]]["elapsed"],5000)
        self.assertEqual((s["lowIndex"],s["peakIndex"],s["lowToClose"],s["peakToClose"]), (4,2,2751,5001))
        self.assertEqual((s["capturePct"],s["giveback"]), ("40.0",18000))

    def test_capture_net_negative_zero_and_missing(self):
        paths = self.model()["moneyPaths"]
        self.assertEqual(paths["205"]["summary"]["capturePct"],"0.0")
        self.assertEqual(paths["209"]["summary"]["capturePct"],"-14.3")
        self.assertEqual(paths["209"]["summary"]["giveback"],800)
        self.assertIsNone(paths["106"]["summary"]["capturePct"])
        self.assertEqual(paths["106"]["summary"]["lowIndex"],0)
        self.assertIsNone(paths["106"]["summary"]["recoveryIndex"])
        self.assertIsNone(paths["201"]["summary"]["lowIndex"])
        for pid in ("102","104","107","214"):
            self.assertIsNone(paths[pid]["summary"])

    def test_time_and_event_links_for_every_eligible_position(self):
        for path in self.model()["moneyPaths"].values():
            s = path["summary"]
            if not s:
                continue
            events = path["events"]
            self.assertEqual(s["duration"],sum(s[k] for k in ("loss","profit","flat")))
            self.assertEqual(s["loss"],sum(b["elapsed"]-a["elapsed"] for a,b in
                                           zip(events,events[1:]) if a["total"]<0))
            for key,amount in [("lowIndex",-path["loss"]),("peakIndex",path["peak"])]:
                if s[key] is not None:
                    self.assertEqual(events[s[key]]["total"],amount)

    def test_two_midnights_and_partial_settlement(self):
        data, feeds, specs = rollover_inputs()
        model = attach(data, feeds, specs, flat_starts={"401"})
        r = model["moneyPaths"]["401"]
        self.assertEqual((r["final"], r["drawdown"]), (1460,140))
        steps = [e for e in r["events"] if e["kind"] in ("swap","partial","exit")]
        self.assertEqual([(e["kind"],e.get("swapChange"),e["accruedSwap"],e["booked"],e["floating"],e["total"])
                          for e in steps], [
            ("swap",-50,-50,0,950,950), ("partial",None,-30,380,570,950),
            ("swap",-90,-120,380,480,860), ("exit",None,0,1460,0,1460)])
        self.assertEqual([e["time"] for e in steps if e["kind"]=="swap"],
                         ["2024-01-02 00:00:00.000","2024-01-03 00:00:00.000"])
        cutoff = 1704240000000
        report = open_excursion(data["deals"][0],cutoff,feeds["LAB-BUY"])
        path = [(d["time_msc"],r) for d,r in zip(data["deals"][:2],model["rows"][:2],strict=True)]
        current = open_path(path,report,specs,(),cutoff,lots="0.6",snapshot=480,swap=-120,
                            opening_flat=True,daily_swaps=data["dailySwaps"]["401"])
        self.assertEqual((current["atCutoff"],current["difference"],current["final"]), (860,0,None))
        self.assertEqual(current["events"][:-1],r["events"][:-2])

    def test_unverified_daily_swaps_do_not_enter_ranking(self):
        data, feeds, specs = rollover_inputs()
        for daily, reason in [
                (None,"swap_schedule_missing"), ({"2024-01-03":-140},"swap_schedule_missing"),
                ({"2024-01-02":-50,"2024-01-03":-89},"swap_schedule_conflict"),
                ({"2024-01-02":-10,"2024-01-03":-130},"swap_schedule_conflict"),
                ({"2024-01-02":-50,"2024-01-04":-90},"swap_schedule_conflict"),
                ({"2024-01-02":-50,"2024-01-03":-90.0},"swap_schedule_conflict")]:
            with self.subTest(daily=daily):
                data["dailySwaps"] = {} if daily is None else {"401":daily}
                model = attach(data,feeds,specs,flat_starts={"401"})
                r = model["moneyPaths"]["401"]
                self.assertEqual((r["reason"], r["final"], r["events"]), (reason,1460,[]))
                self.assertEqual(model["lossOrder"], [])
                self.assertIsNotNone(model["excursions"]["401"]["price"])

    def test_rollover_swap_changes_floating_then_settles_only_once(self):
        close = next(d for d in self.data["deals"] if d["ticket"] == "11032")
        close["swap"] = "-0.50"
        for key in ("balance","equity"):
            self.data[key] = str(D(self.data[key])-D("0.50"))
        result = self.model()["moneyPaths"]["103"]
        partial, swap, high, _, exit_mark = result["events"][3:]
        self.assertEqual((partial["accruedSwap"],partial["total"]), (0,1000))
        self.assertEqual((swap["kind"],swap["time"],swap["lots"]), ("swap","2024-01-02 00:00:00.000","0.6"))
        self.assertEqual((swap["booked"],swap["floating"],swap["total"]), (400,550,950))
        self.assertEqual((high["accruedSwap"],high["total"]), (-50,2750))
        self.assertEqual((exit_mark["accruedSwap"],exit_mark["floating"],result["final"]), (0,0,1550))

    def test_swap_belongs_to_new_reporting_day_only(self):
        midnight = 1704153600000
        deals = {d["ticket"]:d for d in self.data["deals"]}
        path = [(deals[r[1]]["time_msc"],r) for r in self.model()["rows"] if r[1] in ("11030","11031")]
        def check(when, swap, extra_tick=False):
            report = open_excursion(deals["11030"], when, self.feeds["LAB-BUY"])
            if extra_tick:
                report["ticks"].append(dict(report["lastTick"], ms=midnight))
            return open_path(path, report, self.specs, (), when, lots="0.6", snapshot=600+swap,
                             swap=swap, opening_flat=True)
        self.assertEqual(check(midnight-1,0)["atCutoff"], 1000)
        self.assertEqual(check(midnight-1,-50)["reason"], "swap_without_rollover")
        self.assertEqual(check(midnight,-50,True)["reason"], "boundary_order")
        for swap in (-50, 25):
            result = check(midnight, swap)
            self.assertEqual([e["kind"] for e in result["events"][-2:]], ["swap","cutoff"])
            self.assertEqual((result["atCutoff"],result["difference"]), (1000+swap,0))
            self.assertEqual(result["summary"]["duration"], 5000)

    def test_revalue_only_remaining_volume_after_partial(self):
        r = self.model()["moneyPaths"]["103"]
        self.assertEqual((r["loss"],r["peak"],r["drawdown"],r["final"]), (2500,2800,2500,1600))
        part, high = r["events"][3:5]
        self.assertEqual((part["kind"],part["lots"],part["booked"],part["floating"]),
                         ("partial","0.6",400,600))
        self.assertEqual(part["quote"]["bid"], "100.10")
        self.assertEqual((high["booked"],high["floating"],high["total"]), (400,2400,2800))

    def test_same_day_swap_keeps_ledger_but_invalidates_path(self):
        last = next(d for d in self.data["deals"] if d["position_id"]=="106" and d["entry"])
        last.update(swap="-0.30", commission="-0.20", fee="-0.10")
        # A new cost must also be reflected in the snapshot totals.
        with self.assertRaisesRegex(ValueError, "Balance mismatch"):
            self.model()
        adjusted = str(D(self.data["balance"])-D("0.60"))
        self.data.update(balance=adjusted, equity=adjusted)
        r = self.model()["moneyPaths"]["106"]
        self.assertEqual((r["final"],r["reason"],r["events"]), (-160,"swap_without_rollover",[]))
        self.assertIsNone(r["loss"])

    def test_intraday_costs_once_and_terminal_fill_distinct_from_last_tick(self):
        last = next(d for d in self.data["deals"] if d["position_id"]=="106" and d["entry"])
        last.update(commission="-0.50", fee="-0.10")
        adjusted = str(D(self.data["balance"])-D("0.60"))
        self.data.update(balance=adjusted, equity=adjusted)
        r = self.model()["moneyPaths"]["106"]
        self.assertEqual([x["total"] for x in r["events"]], [-200,-100,-100,-160])
        self.assertEqual((r["peak"],r["loss"],r["final"]), (0,200,-160))

    def test_missing_ticks_or_rate_keep_price_and_ledger(self):
        m = self.model()
        for pid,reason in (("102","partial_group"), ("104","no_ticks"), ("107","missing_rate")):
            r = m["moneyPaths"][pid]
            self.assertEqual(r["reason"], reason)
            self.assertIsNone(r["loss"])
            self.assertEqual(r["events"], [])
            self.assertEqual(r["final"], sum(row[-1] for row in m["rows"] if row[3]==pid))
        self.assertEqual(m["excursions"]["107"]["points"]["mae"]["value"], "20")
        self.assertEqual(m["moneyPaths"]["105"]["peak"], 1500)  # price usable without point

    def test_only_effective_conversion_applies(self):
        spec = self.specs[0]
        rate = Rate(spec.start,spec.end,"LAB-FX1","EUR","USD",D("1.2"))
        r = self.model([rate])["moneyPaths"]["107"]
        self.assertEqual((r["loss"],r["peak"]), (2400,4800))
        self.assertEqual(r["events"][1]["rate"], "LAB-FX1")
        self.assertEqual(self.model([rate,rate])["moneyPaths"]["107"]["reason"], "invalid_inputs")

    def test_unknown_start_and_spec_changes_block_full_metrics(self):
        self.starts.remove("101")
        self.specs = [s for s in self.specs if s.symbol!="LAB-PRICE"]
        self.specs = [replace(s,end=instant(self.feeds["LAB-BUY"].window.seen)) if s.symbol=="LAB-BUY"
                      else s for s in self.specs]
        paths = self.model()["moneyPaths"]
        self.assertEqual(paths["101"]["reason"], "unknown_start")
        self.assertEqual(paths["103"]["reason"], "contract_change")
        self.assertEqual(paths["105"]["reason"], "missing_spec")

    def test_partial_fill_tie_or_missing_prior_mark(self):
        d = next(d for d in self.data["deals"] if d["position_id"]=="103" and d["entry"])
        for offset,reason in [(2999,"boundary_order"), (50,"missing_mark")]:
            d["time_msc"] = self.feeds["LAB-BUY"].window.first+offset
            report = self.model()["moneyPaths"]["103"]
            self.assertEqual(report["reason"], reason)
            self.assertIsNone(report["drawdown"])

    def test_no_double_count_or_mutation_and_synthetic_gate(self):
        expected = prices(self.data,self.feeds)
        self.data["deals"].reverse()
        self.data["deals"].append(self.data["deals"][-1].copy())
        model = self.model()
        self.assertEqual({k:model[k] for k in expected}, expected)
        for pid,path in model["moneyPaths"].items():
            self.assertEqual(path["final"], sum(r[-1] for r in model["rows"] if r[3]==pid))
        self.data["synthetic"] = False
        with self.assertRaisesRegex(ValueError, "synthetic v2"):
            self.model()
