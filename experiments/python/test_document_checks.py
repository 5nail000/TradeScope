"""Exercise the documentation guard without altering project files."""
from pathlib import Path
from unittest.mock import patch
import unittest

from document_checks import guide_rows, verify


class DocumentTests(unittest.TestCase):
    def test_guide_metadata(self):
        row = "| MT5G-001 | Пример | Стенд | [Тест](#test) | 2026-12-20 · v1 | Архив | Гипотеза | Без MT5 |"
        def verify_rows(value):
            return guide_rows({Path("sample.md"):value})
        self.assertEqual(verify_rows(row), (1, []))
        for broken in (row+"\n"+row, row.replace("Стенд", "Везде"), row.replace("20 ·", "32 ·"),
                       row.replace("Архив", ""), row.replace("Гипотеза", "Факт"),
                       row.replace("[Тест](#test)", "Слух"), row.replace(" · v1", "")):
            self.assertTrue(verify_rows(broken)[1])

    def test_crosslinks(self):
        result=verify()
        self.assertEqual(result["issues"],[])
        self.assertGreaterEqual(result["requirements"],63)
        self.assertGreaterEqual(result["methods"],21)

    def test_in_memory_mutations(self):
        actual=Path.read_text

        def mutated(path,*args,**kwargs):
            s=actual(path,*args,**kwargs)
            if path.name=="metric-catalog.md":
                s=s.replace("| posted-usd-v2 | [TEST-", "| unknown-method | [TEST-")
            if path.name=="TradeScope-Risk.html":
                s=s.replace('id="restart"', 'id="other-section"')
            if path.name=="20-traceability.md":
                s=s.replace("BR-001 → UC-001","BR-002 → UC-001")
                s=s.replace("FR-DASH-001","FR-DASH-999")
                s+="\n### TEST-OPS-001\n\n[broken](#no-such-reference)\n"
            return s
        with patch.object(Path,"read_text",mutated):
            errors="\n".join(verify()["issues"])
        for expected in ("Unknown method","Mismatched business goal","Unlinked requirement",
                         "Unknown requirement","Duplicate scenario","Missing heading","Missing HTML id"):
            self.assertIn(expected,errors)


if __name__=="__main__":
    unittest.main()
