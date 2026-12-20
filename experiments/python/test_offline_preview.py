import json
import re
import unittest

from offline_preview import FLAGS, generate, project, render


class PreviewTests(unittest.TestCase):
    def setUp(self):
        self.rows = generate()

    def test_repeat_and_coverage(self):
        data = project(self.rows)
        self.assertEqual(data, project(generate()))
        self.assertEqual(set(FLAGS), {r["flag"] for r in data["rows"]})
        self.assertEqual(len(data["names"]), 12)
        self.assertEqual(len({r["symbol"] for r in data["rows"]}), 7)
        self.assertEqual({r["account"] for r in data["rows"]}, {0, 1})
        self.assertEqual(len(set(r["id"] for r in data["rows"])), 986)
        self.assertEqual(max(r["day"] for r in data["rows"]),119)

    def test_report_contains_only_selected_records(self):
        raw = render(project(self.rows, True))
        self.assertNotIn("PRIVATE_", raw)
        self.assertNotIn("Gold Grid", raw)
        self.assertNotIn("US100", raw)
        data = json.loads(re.search(r"const data=(.+);", raw)[1])
        self.assertEqual(len(data["rows"]), 278)
        self.assertEqual(sum(r["profit"] for r in data["rows"] if not r["opened"]), 268204)
        self.assertEqual({(r["account"],r["group"]) for r in data["rows"]}, {(0,0)})
        for r in data["rows"]:
            self.assertFalse({"raw_id","private","comment","login","server","settings"} & r.keys())

    def test_hostile_text_omitted_or_rejected(self):
        marker = "</script><img src=x>"
        for r in self.rows:
            r["comment"] = r["private"] = marker
        self.assertNotIn(marker, render(project(self.rows,True)))
        self.rows[0]["profit"] = marker
        with self.assertRaises(ValueError):
            project(self.rows)

    def test_matching_examples_and_net(self):
        data = project(self.rows)
        a = [r for r in data["rows"] if r["account"] == 0 and r["day"] >= 90]
        self.assertEqual(sum(r["profit"] for r in a if not r["opened"]),207515)
        self.assertEqual(sum(r["profit"] for r in a if r["opened"]),-14300)
        for i, win in enumerate(data["windows"]):
            for limit in (500,1000):
                self.assertEqual(set(win[f"at_least_{limit}"]), {"fraction"})
            batch = [r for r in a if r["window"] == i]
            self.assertEqual(len(batch),20)
            self.assertEqual({r["ms"] for r in batch},{win["p50"]})
            self.assertEqual({r["side"] for r in batch},{0})
        ref = next(r for r in a if r["flag"] == "ticks")
        self.assertEqual(ref["profit"],data["tickPath"][-1])
        self.assertEqual(ref["mae"],-min(data["tickPath"]))

    def test_no_external_content(self):
        for limited in [True,False]:
            html = render(project(self.rows,limited))
            self.assertIn("connect-src 'none'",html)
            self.assertIn("DEMO / SYNTHETIC DATA",html)
            self.assertNotRegex(html,r'(?i)https?://|<script\s+src|<link\s+href|\bfetch\s*\(')


if __name__ == "__main__":
    unittest.main()
