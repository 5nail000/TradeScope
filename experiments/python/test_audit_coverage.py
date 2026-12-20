"""Prevent losing or duplicating audit findings during handoff."""
from pathlib import Path
import re
import unittest

AUDITS = Path(__file__).resolve().parents[2]/"docs"/"audits"


class AuditMap(unittest.TestCase):
    def test_findings(self):
        src = (AUDITS/"dialog-014.md").read_text(encoding="utf-8")
        followup = (AUDITS/"dialog-014-followup.md").read_text(encoding="utf-8")
        expected = re.findall(r"^### (AUD-\d{3}) ·",src,re.M)
        rows = [s for s in followup.splitlines() if s.startswith("| AUD-")]
        self.assertEqual(len(expected),23)
        self.assertCountEqual([row.split("|")[1].strip() for row in rows],expected)
        critical = re.findall(r"^### (AUD-\d{3}) · Critical",src,re.M)
        self.assertCountEqual(critical,re.findall(r"^- (AUD-\d{3})\.",followup,re.M))
        for row in rows:
            self.assertTrue(all(x.strip() for x in row.split("|")[1:-1]))
            links = re.findall(r"\]\(([^)]+)\)",row)
            self.assertEqual(len(links),3)
            for path in links:
                self.assertTrue((AUDITS/path).is_file(),path)
            self.assertIn("def test_",(AUDITS/links[-1]).read_text(encoding="utf-8"))
