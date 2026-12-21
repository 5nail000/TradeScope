"""History stop estimates on synthetic records only."""
from dataclasses import replace
import unittest

from history_stops import attach, lesson, sample
from tickmill_dashboard import project


class HistoryStops(unittest.TestCase):
    def test_sides_touch_and_revised_level(self):
        rows = lesson()["stops"]
        for key in ("501","502","503","504"):
            r = rows[key]
            self.assertEqual((r["waiting"],r["delay"],r["jump"]), (3600000,80,key!="503"))
        self.assertEqual([x[2] for x in rows["501"]["ticks"]],["99.99","100.01"])
        self.assertEqual([x[1] for x in rows["502"]["ticks"]],["100.01","99.99"])
        self.assertEqual(rows["504"]["revision"],2)
        self.assertEqual(rows["504"]["trigger"],"2024-01-01 11:03:00.000")

    def test_missing_evidence_keeps_actual_fills_and_separate_market_exits(self):
        data,evidence = sample()
        base = project(data)
        model = attach(data,evidence)
        for field in ("timing","rows","balance","equity"):
            self.assertEqual(model[field],base[field])
        for key in model["stops"]:
            self.assertEqual(model["timing"][key]["quality"],"pending")
            self.assertIsNone(model["timing"][key]["first_ms"])
            self.assertEqual(model["timing"][str(int(key)+100)]["first_ms"],45)
        for key,state in (("505","gap"),("506","no_baseline"),("507","unknown_level")):
            r = model["stops"][key]
            self.assertEqual(r["state"],state)
            self.assertTrue(r["price"] and r["fill"])
            for name in ("waiting","trigger","delay","jump"):
                self.assertIsNone(r[name])
        self.assertIsNone(model["stops"]["507"]["level"])

    def test_refuse_mixed_or_wrong_evidence(self):
        data,events = sample()
        with self.assertRaises(ValueError):
            attach(dict(data,synthetic=False),events)
        stop,window,proof = events["501"]
        for bad in [dict(kind="SELL_STOP"),dict(first_fill=stop.first_fill+1),dict(fill_price=10000)]:
            with self.assertRaises(ValueError):
                attach(data,{"501":(replace(stop,**bad),window,proof)})
        r = attach(data,{"501":(replace(stop,source="other"),window,proof)})["stops"]["501"]
        self.assertEqual((r["state"],r["delay"]),("unlinked",None))
