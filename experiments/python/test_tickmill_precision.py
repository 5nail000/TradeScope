"""Synthetic preflight inputs. No broker or private data."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from test_order_timing import sample
import tickmill_precision as precision
from tickmill_store import connect, publish


class PrecisionTests(unittest.TestCase):
    def test_exact_source_and_duplicates(self):
        data = sample()
        data["deals"].append(dict(data["deals"][1]))
        report, _ = precision.audit(json.dumps(data))
        self.assertFalse(report["requiresReview"])
        self.assertEqual((report["fills"], report["identifiers"]), (3, 24))

    def test_decimal_tail_hidden_by_binary_parser_is_reported(self):
        raw = json.dumps(sample()).replace('"commission": -0.2', '"commission": -0.2000000000000000001')
        report, model = precision.audit(raw)
        self.assertTrue(report["requiresReview"])
        self.assertEqual(report["offCentGrid"]["commission"], 1)
        self.assertEqual(model["rows"][0][13], -20)
        self.assertEqual(report["dailyDifferences"], 0)

    def test_check_lots_before_quantizing(self):
        self.assertTrue(precision.volume("999999999999.99999999"))
        self.assertTrue(precision.volume("0", remaining=True))
        for v in ("1000000000000", "0.1000000001", "0.100000000"):
            self.assertFalse(precision.volume(v))
        for v in (0, -1, True, "NaN", "Infinity"):
            with self.assertRaises(ValueError):
                precision.volume(v)
        data = sample()
        data["order_rows"][0]["volume_initial"] = 0.30000000000000004
        report, _ = precision.audit(json.dumps(data))
        self.assertEqual(report["outsideVolumeFormat"]["initial"], 1)
        self.assertTrue(report["requiresReview"])

    def test_ambiguous_input_or_subcent_fee_rejected(self):
        raw = json.dumps(sample())
        for invalid in ('{"balance":"0",'+raw[1:], raw.replace('"fee": 0,','"fee": 0.005,'),
                        raw.replace('"magic": "101"', '"magic": "18446744073709551616"')):
            with self.assertRaises(ValueError):
                precision.audit(invalid)

    def test_read_only_archive_match(self):
        with TemporaryDirectory() as folder, patch.object(precision, "PRIVATE", Path(folder)):
            path = Path(folder)/"history-v2.json"
            source = dict(sample(), source_ref="a"*64)
            path.write_text(json.dumps(source), encoding="utf8")
            db = connect(path.with_suffix(".sqlite"))
            try:
                publish(db, precision.PROFILE, precision.audit(path.read_bytes())[1])
            finally:
                db.close()
            before = {p.name:p.read_bytes() for p in Path(folder).iterdir()}
            self.assertFalse(precision.check()["requiresReview"])
            self.assertEqual(before, {p.name:p.read_bytes() for p in Path(folder).iterdir()})
            source["captured"] = "2024-02-01T00:00:00+00:00"
            path.write_text(json.dumps(source), encoding="utf8")
            with self.assertRaisesRegex(ValueError, "published"):
                precision.check()
