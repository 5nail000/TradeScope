"""HISTORY-24. Control values in USD cents."""
import unittest
from decimal import Decimal as D

from history_drawdown import daily_path, drawdown_series, lesson
from history_open import lesson as day_lesson
from metric_boundaries import AccountMark


class DrawdownTests(unittest.TestCase):
    def path(self, values, covered=True):
        marks = [AccountMark(100+t,D(v),D(v)) for t,v in values]
        return drawdown_series(marks,max_age_ms=10,covered=covered)["episodes"]["equity"]

    def test_daily_equity_is_observed_only_and_belongs_to_the_same_account(self):
        model = day_lesson()
        s = model["dayDrawdown"]
        self.assertFalse(s["complete"])
        self.assertEqual([p["ms"] for p in s["points"] if p["gap"]], [43189000])
        self.assertEqual((s["observed"]["balance"],s["observed"]["equity"]), (100,33200))
        self.assertEqual((s["episodes"]["balance"]["peak"],s["episodes"]["balance"]["low"]), (4,5))
        self.assertEqual(s["episodes"]["equity"],dict(peak=6,low=7,recovery=None,recoveryMs=None))
        self.assertEqual(s["points"][7]["at"], "2024-01-02 11:59:57.250")
        self.assertEqual(s["points"][-1]["equity"], model["equity"])
        self.assertEqual(model["drawdownLab"]["source"], "LAB-DD")

    def test_daily_path_rejects_unmatched_account_and_incomplete_ledger(self):
        model = day_lesson()
        rows = [(p["ms"],p["balance"],p["equity"]) for p in model["dayDrawdown"]["points"]]
        for i,j in [(0,1),(3,1),(-1,2),(-1,0)]:
            changed = list(rows)
            changed[i] = tuple(x+int(k==j) for k,x in enumerate(rows[i]))
            with self.assertRaises(ValueError):
                daily_path(model,changed,max_age_ms=5000)
        for changes in [dict(accountSnapshots={}),dict(synthetic=False),dict(rows=model["rows"][:-1]),
                        dict(funds=[["2024-01-02 01:00:00.000",1000]])]:
            with self.assertRaises(ValueError):
                daily_path(dict(model,**changes),rows,max_age_ms=5000)

    def test_exact_episode_and_independent_series(self):
        episodes = lesson()["full"]["episodes"]
        self.assertEqual(episodes["adjusted_equity"],dict(peak=1,low=2,recovery=3,recoveryMs=10))
        self.assertEqual(episodes["adjusted_balance"],dict(peak=4,low=5,recovery=None,recoveryMs=None))
        self.assertEqual(episodes["equity"],dict(peak=0,low=2,recovery=None,recoveryMs=None))
        self.assertEqual(episodes["balance"]["low"],1)

    def test_last_equal_high_first_equal_low_and_exact_recovery(self):
        path = [(0,10),(2,10),(5,7),(8,7),(10,9),(14,10),(17,7),(18,11)]
        self.assertEqual(self.path(path),dict(peak=1,low=2,recovery=5,recoveryMs=9))

    def test_no_loss_has_no_imaginary_episode(self):
        self.assertIsNone(self.path([(0,10),(4,10),(5,12)]))

    def test_gap_and_unverified_coverage_keep_only_observations(self):
        for points,covered in [([(0,10),(5,8),(20,12)],True), ([(0,10),(5,8),(10,12)],False)]:
            self.assertEqual(self.path(points,covered),dict(peak=0,low=1,recovery=2,recoveryMs=None))
        self.assertEqual(lesson()["gap"]["episodes"]["adjusted_equity"],
                         dict(peak=3,low=4,recovery=None,recoveryMs=None))

    def test_signed_flows_and_recovery(self):
        full = lesson()["full"]
        self.assertTrue(full["complete"])
        self.assertEqual(full["observed"], dict(balance=40000,equity=43000,
                                                adjusted_balance=1000,adjusted_equity=3000))
        self.assertEqual([p["flow"] for p in full["points"]], [0,-40000,0,0,10000,0])
        self.assertEqual([p["adjusted_equity"] for p in full["points"]],
                         [100000,100000,97000,105000,105000,103000])
        self.assertFalse(any(p["gap"] for p in full["points"]))

    def test_missing_trough_is_observed_only(self):
        gap = lesson()["gap"]
        self.assertFalse(gap["complete"])
        self.assertEqual([p["ms"] for p in gap["points"] if p["gap"]],[30])
        self.assertEqual(gap["observed"]["adjusted_equity"],2000)
        self.assertEqual(gap["observed"]["equity"],40000)

    def test_unverified_coverage_and_invalid_funding(self):
        start = AccountMark(0,D(100),D(100))
        self.assertFalse(drawdown_series([start,AccountMark(10,D(90),D(90))],
                                         max_age_ms=10,covered=False)["complete"])
        for path in [[start], [start,start], [start,AccountMark(11,D(90),D(90),D(-10))],
                     [start,AccountMark(10,D(90),D(89),D(-10))]]:
            with self.assertRaises(ValueError):
                drawdown_series(path,max_age_ms=10,covered=True)
