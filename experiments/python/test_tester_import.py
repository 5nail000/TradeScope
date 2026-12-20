"""Small independent fixtures. No tester binaries or private reports."""
from decimal import Decimal
from hashlib import sha256
import unittest

from tester_import import ingest, parse


def example(en=False, empty=False):
    if en:
        totals = ["Currency:", "Initial Deposit:", "Total Deals:", "Total Net Profit:"]
        columns = "Time Deal Symbol Type Direction Volume Price Order Commission Swap Profit Balance Comment"
    else:
        totals = ["Валюта:", "Начальный депозит:", "Всего сделок:", "Чистая прибыль:"]
        columns = "Время Сделка Символ Тип Направление Объём Цена Ордер Комиссия Своп Прибыль Баланс Комментарий"
    rows = list(zip(totals, ["USD", "1 000.00", "0" if empty else "1", "0" if empty else "3.75"]))
    rows.append(columns.split())
    if not empty:
        rows.append(["2026.01.02 10:11:12", "9", "LAB", "sell", "out", "0,10", "20.00", "3",
                     "-0.25", "0", "4", "1 003.75", "sensitive"])
        rows.append(["", "-0.25", "0", "4", "1 003.75", ""])
    doc = "<table>" + "".join("<tr>" + "".join("<td>"+x+"</td>" for x in r) + "</tr>" for r in rows) + "</table>"
    return doc.encode("utf-8" if en else "utf-16")


class ImportTests(unittest.TestCase):
    def test_both_languages(self):
        for en in (True, False):
            r = parse(example(en))
            self.assertEqual(r["locale"], "en" if en else "ru")
            self.assertEqual(r["trades"][0]["time"].isoformat(), "2026-01-02T10:11:12")
            self.assertEqual(r["trades"][0]["volume"], Decimal(".10"))
            self.assertEqual(r["net"], Decimal("3.75"))
            self.assertTrue(r["footer_checked"])
            self.assertNotIn("sensitive", str(r))
            self.assertIsNone(r["settings_hash"])
            self.assertFalse(r["exact_match"])

    def test_offline_and_idempotent(self):
        data = b'<img src="https://invalid.invalid/"><script>throw 1</script>' + example(True)
        tests = {}
        self.assertIs(ingest(tests, data), ingest(tests, data))
        self.assertEqual(len(tests), 1)

    def test_unknown_column_or_locale(self):
        for bad in (b"Zeit", b""):
            with self.assertRaises(ValueError):
                parse(example(True).replace(b"Time", bad))

    def test_empty_section(self):
        self.assertEqual(parse(example(empty=True))["trades"], [])
        with self.assertRaises(ValueError):
            parse(example(True, True).replace(b">0<", b">1<", 1))

    def test_no_partial_insert(self):
        tests = {}
        for data in [b"<Workbook/>", b"<?xml version='1.0'?>", b"Optimization Results"+example(True),
                     example(True).replace(b"3.75", b"3.76", 1),
                     example(True).replace(b"1 003.75", b"1 004.75", 1),
                     example(True).replace(b"0,10", b"NaN")]:
            with self.assertRaises(ValueError):
                ingest(tests, data)
        self.assertEqual(tests, {})


if __name__ == "__main__":
    for en in (False, True):
        print("EN" if en else "RU", sha256(example(en)).hexdigest())
    unittest.main()
