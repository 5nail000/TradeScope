"""Independent oracles for POC-009. No terminal or private files required."""
from dataclasses import replace
from datetime import datetime as dt, timedelta
from decimal import Decimal as D
from pathlib import Path
import tempfile
import unittest

from broker_time import Calendar, Offset, Record, MS, UTC, clock_summary, elapsed, history, partition, version_at
from time_cases import (AUTUMN, DAY, DST, FIXED, MIDNIGHT, REPEATED, SPRING, dashboard,
                        day_case, dst_case, latency_case, rows, version_case)


class CalendarTests(unittest.TestCase):
    def test_every_minute_of_both_transition_days(self):
        for day, expected, state in [(dt(2026, 3, 29), 1380, "skipped"),
                                     (dt(2026, 10, 25), 1500, "ambiguous")]:
            instants = []
            unresolved = []
            for minute in range(1440):
                stamp = DST.resolve(day + timedelta(minutes=minute))
                instants.extend(stamp.candidates)
                if stamp.utc is None:
                    unresolved.append((minute, stamp.state))
            self.assertEqual(unresolved, [(m, state) for m in range(120, 180)])
            start = DST.resolve(day).utc
            self.assertEqual(sorted(instants), [start + timedelta(minutes=m) for m in range(expected)])

    def test_chronological_order_during_repeated_hour(self):
        early = Record("x", REPEATED.replace(minute=50), D(1), offset_minutes=180)
        late = Record("y", REPEATED.replace(minute=10), D(1), offset_minutes=120)
        hour = timedelta(hours=1)
        periods, _, _ = partition([late, early], DST, [AUTUMN - hour, AUTUMN + hour])
        self.assertEqual(periods, [[early, late]])

    def test_fold_requires_evidence(self):
        a, b = [DST.resolve(REPEATED, x) for x in (180, 120)]
        self.assertEqual(a.utc, dt(2026, 10, 24, 23, 30, tzinfo=UTC))
        self.assertEqual(b.utc, dt(2026, 10, 25, 0, 30, tzinfo=UTC))
        self.assertEqual(elapsed(a, b)["ms"], 3600000)
        pending = DST.resolve(REPEATED)
        self.assertEqual((pending.state, pending.local, pending.utc), ("ambiguous", REPEATED, None))
        self.assertEqual(pending.candidates, (a.utc, b.utc))
        self.assertEqual(DST.resolve(REPEATED, 60).state, "conflict")
        self.assertIsNone(elapsed(pending, b)["ms"])

    def test_spring_gap_and_adjacent_milliseconds(self):
        at = dt(2026, 3, 29, 2)
        self.assertEqual(DST.resolve(at - MS).utc, SPRING - MS)
        self.assertEqual(DST.resolve(at).state, "skipped")
        self.assertEqual(DST.resolve(at.replace(hour=3) - MS).state, "skipped")
        self.assertEqual(DST.resolve(at.replace(hour=3)).utc, SPRING)
        self.assertEqual(dst_case()["day_hours"], [23, 25])

    def test_no_current_offset_fallback(self):
        self.assertEqual(Calendar().resolve(REPEATED).state, "uncovered")
        self.assertEqual(DST.resolve(dt(2025, 6, 3)).state, "uncovered")
        self.assertEqual(DST.resolve(DAY).source, "LAB-summer")
        self.assertEqual(DST.resolve(dt(2026, 12, 19)).offset_minutes, 120)
        with self.assertRaises(ValueError):
            DST.resolve(AUTUMN)

    def test_bad_evidence(self):
        with self.assertRaises(ValueError):
            Calendar(DST.rules[0], DST.rules[2])
        with self.assertRaises(ValueError):
            Calendar(Offset(SPRING, AUTUMN, 180, ""))
        with self.assertRaises(ValueError):
            Calendar(*reversed(DST.rules))

    def test_unresolved_items_stay_visible_outside_totals(self):
        records = [Record("first", REPEATED, D(1), offset_minutes=180),
                   Record("second", REPEATED, D(1), offset_minutes=120),
                   Record("unknown", REPEATED, D(7)),
                   Record("invalid", dt(2026, 3, 29, 2, 30), D(5))]
        periods, pending, outside = partition(records, DST, [AUTUMN - timedelta(hours=1),
                                                            AUTUMN, AUTUMN + timedelta(hours=1)])
        self.assertEqual(periods, [[records[0]], [records[1]]])
        self.assertEqual({r.id: stamp.state for r, stamp in pending},
                         {"unknown": "ambiguous", "invalid": "skipped"})
        self.assertFalse(outside)


class DayTests(unittest.TestCase):
    def test_overlapping_history_and_midnight(self):
        case = day_case()
        self.assertEqual((case["whole"], case["split"]), (9, 11))
        self.assertEqual(case["periods"], [["prior", "D1", "D2", "D3", "D4", "C1", "last"],
                                           ["D5", "same_second"]])
        self.assertEqual(case["bounds"][1], dt(2026, 6, 3, 21, tzinfo=UTC))
        order = case["timeline"][0]["record"]
        self.assertLess(order.setup, DAY)
        self.assertEqual(history([order], DAY, DAY), [order])

    def test_right_edge_and_duplicate_d1(self):
        bounds = [FIXED.resolve(x).utc for x in (DAY, MIDNIGHT)]
        data = rows()
        (today,), pending, outside = partition(reversed(data + [data[0]]), FIXED, bounds)
        self.assertEqual(outside, [data[-1]])
        self.assertFalse(pending)
        self.assertEqual(dashboard(today, groups=("scalpers", "gold")), day_case()["account"])
        with self.assertRaises(ValueError):
            partition(data + [replace(data[0], amount=D(21))], FIXED, bounds)

    def test_group_union_and_account_reconciliation(self):
        r = day_case()["account"]
        self.assertEqual(r["columns"], {"gold": 12, "scalpers": 23})
        self.assertEqual(r["selected"], ["D1", "D2", "D3"])
        self.assertEqual((r["net"], r["floating"], r["change"], r["contribution"]), (15, -30, 70, 85))
        self.assertEqual((r["realized"], r["balance"], r["opening_equity"], r["equity"]), (20, 10220, 9900, 10190))
        self.assertEqual(r["trading"], 90)
        self.assertEqual(r["equity"] - r["opening_equity"] - r["funding"] - r["trading"], 0)

    def test_missing_opening_does_not_invent_zero(self):
        r = day_case()["no_opening"]
        self.assertEqual((r["net"], r["floating"]), (15, -30))
        self.assertTrue(all(r[k] is None for k in ("change", "contribution", "opening_equity", "trading")))


class TimeAttributionTests(unittest.TestCase):
    def test_exact_cut_and_revision(self):
        r = version_case()
        self.assertEqual(r["exact_boundary"]["version"], "V2/B")
        self.assertEqual(r["original"], {"versions": ["V1/A", "V2/B"], "mixed": True})
        self.assertEqual(r["corrected"], {"versions": ["V1/A", "V1/A"], "mixed": False})
        self.assertEqual([price for _, price in r["fills"]], [100, D("100.50")])
        rev = r["revisions"][0]
        self.assertEqual(rev["replacement"] - rev["previous"], timedelta(hours=1))

    def test_conflicts_and_unresolved_boundaries(self):
        r = version_case()
        for key, state in [("overlap", "conflict"), ("unknown_time", "ambiguous"),
                           ("unknown_cut", "unresolved_boundary")]:
            self.assertEqual(r[key], dict(state=state, version=None))
        self.assertEqual(version_at(FIXED.resolve(DAY), [])["state"], "unassigned")

    def test_history_does_not_imply_roundtrip(self):
        a, b = latency_case().values()
        self.assertLess(a["fill"].local, a["registration"].local)
        self.assertEqual([r["server"]["ms"] for r in (a, b)], [1000, 5])
        self.assertEqual([r["independent_control"]["ms"] for r in (a, b)], [1020, 1025])
        self.assertEqual(sum(r["server"]["threshold_met"] for r in (a, b)), 1)
        for row in (a, b):
            self.assertIsNone(row["history_only_roundtrip"])
            self.assertEqual(row["ping_ms"], D("3.2"))

    def test_uncertainty_and_negative_intervals(self):
        a, b = FIXED.resolve(DAY), FIXED.resolve(DAY + 1000*MS)
        self.assertIsNone(elapsed(a, b, 1)["threshold_met"])
        self.assertEqual(elapsed(a, b, 1001)["state"], "uncertain_order")
        self.assertEqual(elapsed(b, a), dict(ms=None, threshold_met=None, state="conflict"))

    def test_stalled_clock_is_not_a_calendar(self):
        with tempfile.TemporaryDirectory() as folder:
            f = Path(folder, "observer.tsv")
            f.write_text("health\t1\t2026.12.18 23:59:56\t2026.12.19 00:57:40\t1\n"
                         "health\t2\t2026.12.18 23:59:56\t2026.12.19 00:58:41\t1\n"
                         "health\t3\t2026.12.19 01:00:00\t2026.12.19 00:59:41\t0\n", encoding="utf-8")
            r = clock_summary(f)
        self.assertEqual((r["samples"], r["server_span_s"], r["gmt_span_s"]), (2, 0, 61))
        self.assertIsNone(r["independent_utc"])
        self.assertIsNone(r["trade_server"])


if __name__ == "__main__":
    unittest.main()
