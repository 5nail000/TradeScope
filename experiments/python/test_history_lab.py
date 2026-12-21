"""Offline lab uses only explicit synthetic models."""
import unittest

from history_lab import documents, page


class HistoryLabTests(unittest.TestCase):
    def test_synthetic_boundary(self):
        for model in ({},{"synthetic":False},{"synthetic":1}):
            with self.assertRaises(ValueError):
                page(model)

    def test_repeatable_pages(self):
        files = documents()
        self.assertEqual(set(files),{"index.html","day.html","day-corrected.html","risk.html","execution.html","stops.html","response.html"})
        self.assertEqual(files,documents())
        for name,html in files.items():
            self.assertIn("DEMO / SYNTHETIC DATA",html)
            self.assertIn("connect-src 'none'",html)
            self.assertNotRegex(html.lower(),r"tickmill|two matching reads|суммы сверены с терминалом|file:///|private[/\\]")
            if name!="index.html":
                if name!="day-corrected.html":
                    self.assertIn('href="'+name+'"',files["index.html"])
                self.assertIn('"labPage":true',html)
                self.assertIn('"synthetic":true',html)
        self.assertIn('"dayDrawdown":',files["day.html"])
        self.assertIn('"current":"original"',files["day.html"])
        self.assertIn('"current":"corrected"',files["day-corrected.html"])
        self.assertIn('"previewWinners":true',files["risk.html"])
        self.assertIn('"previewOverview":true',files["execution.html"])
        self.assertIn('"stops":',files["stops.html"])
