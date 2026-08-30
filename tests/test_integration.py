import tempfile
import unittest
from pathlib import Path

from src.functions import ERR_CIRCULAR, ERR_DIV0, ERR_NAME, ERR_REF
from src.sheet import Sheet
from src.storage import load, save


class IntegrationTests(unittest.TestCase):
    def test_arithmetic_functions_and_incremental_recalculation(self):
        sheet = Sheet()
        sheet.set_cell("A1", "2")
        sheet.set_cell("A2", "3")
        sheet.set_cell("B1", "=SUM(A1:A2)")
        sheet.set_cell("C1", "=B1*2")
        self.assertEqual(sheet.get_value("C1"), 10.0)
        sheet.set_cell("A2", "8")
        self.assertEqual(sheet.get_value("B1"), 10.0)
        self.assertEqual(sheet.get_value("C1"), 20.0)

    def test_required_errors_and_parser_position(self):
        sheet = Sheet()
        sheet.set_cell("A1", "=1/0")
        sheet.set_cell("A2", "=UNKNOWN(1)")
        sheet.set_cell("A3", "=Z999")
        sheet.set_cell("A4", "=1+")
        self.assertEqual(sheet.get_value("A1"), ERR_DIV0)
        self.assertEqual(sheet.get_value("A2"), ERR_NAME)
        self.assertEqual(sheet.get_value("A3"), ERR_REF)
        self.assertIn("at character 3", sheet.get_value("A4"))

    def test_direct_and_indirect_circular_references(self):
        sheet = Sheet()
        sheet.set_cell("A1", "=A1")
        self.assertEqual(sheet.get_value("A1"), ERR_CIRCULAR)
        sheet = Sheet()
        sheet.set_cell("A1", "=B1")
        sheet.set_cell("B1", "=A1")
        self.assertEqual(sheet.get_value("A1"), ERR_CIRCULAR)
        self.assertEqual(sheet.get_value("B1"), ERR_CIRCULAR)

    def test_hand_written_storage_round_trip(self):
        sheet = Sheet()
        sheet.set_cell("A1", "42")
        sheet.set_cell("B1", "=SUM(A1:A5)")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "demo.sheet"
            save(sheet, path)
            self.assertEqual(path.read_text(encoding="utf-8"), "A1=42\nB1==SUM(A1:A5)\n")
            restored = Sheet()
            self.assertEqual(load(restored, path), 2)
            self.assertEqual(restored.source("B1"), "=SUM(A1:A5)")


if __name__ == "__main__":
    unittest.main()
