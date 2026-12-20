import unittest
from dataclasses import replace

from stop_versions import Cut, Level, Stop, reconstruct
from stop_versions_report import START, END, SOURCE, PROOF, cases, snapshot
from tick_windows import digest


class StopVersionsTest(unittest.TestCase):
    def setUp(self):
        self.base = Stop("BUY_STOP", START, END, (Level(1, START, 10000),), SOURCE, 10003)
        self.rows = [(-100, 9997, 9999), (0, 9999, 10001)]

    def check(self, reason, *, rows=None, order=None, **options):
        window = snapshot(self.rows if rows is None else rows)
        result = reconstruct(order or self.base, window, **(PROOF | options))
        self.assertEqual(reason, result["state"])
        self.assertIsNone(result["broker_activation_ms"])
        if reason != "estimated":
            for key in ("observed_ms", "trigger_quote_ms", "jump"):
                self.assertIsNone(result[key])
        return result

    def test_symmetric_controls(self):
        for kind, step in (("BUY_STOP", 1), ("SELL_STOP", -1)):
            data = cases(kind)
            for k, v in data.items():
                with self.subTest(kind=kind, case=k):
                    self.assertIsNone(v["broker_activation_ms"])
                    self.assertEqual(v["fill_price"], 10000 + 3*step)
                    if v["state"] != "estimated":
                        self.assertIsNone(v["observed_ms"])
            for name in ("original", "revised", "A"):
                result = data[name]
                self.assertEqual((80, 0, True, 10000+step, 10000),
                                 tuple(result[k] for k in ("observed_ms", "trigger_quote_ms",
                                                          "jump", "price", "level")))
            self.assertEqual(data["revised"]["revision"], 2)
            self.assertEqual(data["final_level_only"]["observed_ms"], 1080)
            self.assertEqual(data["touch"]["observed_ms"], 80)
            self.assertIs(data["touch"]["jump"], False)
            for name, state in dict(other_side_only="no_crossing", stop_limit="unsupported",
                                    revision_gap="unknown_level", quote_gap="gap",
                                    no_new_baseline="no_baseline", same_unknown="ambiguous_boundary",
                                    same_after_1="no_baseline", same_after_2="no_baseline",
                                    AB="disputed_history", ABA_restart="disputed_history").items():
                self.assertEqual(data[name]["state"], state)
            self.assertEqual(data["same_after_0"]["observed_ms"], 580)
            self.assertIs(data["same_after_0"]["jump"], False)

    def test_proof_required(self):
        self.check("unsupported", rule_known=False)
        self.check("unlinked", source="other")
        self.check("unlinked", linked_same_clock=False)
        self.check("gap", coverage_verified=False)

    def test_first_transition_wins(self):
        rows = self.rows + [(10, 9998, 9999), (20, 9999, 10000)]
        self.assertEqual(self.check("estimated", rows=rows)["observed_ms"], 80)

    def test_invalid_levels(self):
        first = self.base.levels[0]
        for levels in ((), (Level(1, START+1, 10000),), (first, Level(3, -500, 10001)),
                       (first, Level(2, END, 10001)), (Level(1, START, None),)):
            self.check("unknown_level", order=replace(self.base, levels=levels))
        self.check("ambiguous_revision", order=replace(
            self.base, levels=(first, Level(2, -500, 10001), Level(3, -500, 10002))))

    def test_later_revision_does_not_erase_crossing(self):
        order = replace(self.base, levels=self.base.levels+(Level(2, 1, 10004),))
        result = self.check("revision_after_crossing", order=order)
        self.assertEqual((result["revision"], result["price"]), (1, 10001))

    def test_cut_bound_to_group(self):
        group = [(END, 9999, 10000)]
        rows = self.rows[:1]+group
        self.check("ambiguous_boundary", rows=rows)
        for n, state in ((-1, "ambiguous_boundary"), (0, "no_crossing"),
                         (1, "estimated"), (2, "ambiguous_boundary")):
            order = replace(self.base, fill_cut=Cut(n, digest(group)))
            result = self.check(state, rows=rows, order=order)
            if n == 1:
                self.assertEqual(result["observed_ms"], 0)
                self.check("ambiguous_boundary", rows=rows[:1]+[(END, 9999, 10001)], order=order)

    def test_placement_boundary(self):
        rows = [(START, 9998, 9999), self.rows[1]]
        self.check("ambiguous_boundary", rows=rows)
        for n, state in ((0, "estimated"), (1, "no_baseline")):
            start = Level(1, START, 10000, Cut(n, digest(rows[:1])))
            self.check(state, rows=rows, order=replace(self.base, levels=(start,)))

    def test_partial_recovery_and_deletion(self):
        window = snapshot(self.rows[:1], partial_ms=0)
        self.assertEqual(reconstruct(self.base, window, **PROOF)["state"], "gap")
        window.push(0, END, self.rows[1:])
        self.assertEqual(reconstruct(self.base, window, **PROOF)["observed_ms"], 80)
        window.push(0, END, [])
        self.assertEqual(reconstruct(self.base, window, **PROOF)["state"], "disputed_history")

    def test_invalid_input(self):
        self.check("invalid_interval", order=replace(self.base, first_fill=None))
        self.check("invalid_interval", order=replace(self.base, first_fill=START-1))
        for bad in ((0, 0, 10000), (0, 10001, 10000), (0, 9999, None), (0, 9999)):
            self.check("invalid_quote", rows=self.rows[:1]+[bad])
