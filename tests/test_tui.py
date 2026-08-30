import os
import unittest
from unittest.mock import patch

from src.sheet import Sheet
from src.tui import TerminalUI


@unittest.skipUnless(os.name == "nt", "Windows key reader test")
class TuiKeyTests(unittest.TestCase):
    def test_s_is_text_while_editing_but_save_while_navigating(self):
        ui = TerminalUI(Sheet())
        with patch("msvcrt.getwch", return_value="s"):
            self.assertEqual(ui._read_key(editing=True), "s")
        with patch("msvcrt.getwch", return_value="s"):
            self.assertEqual(ui._read_key(editing=False), "SAVE")

    def test_enter_commits_an_edit(self):
        ui = TerminalUI(Sheet())
        with patch("msvcrt.getwch", return_value="\r"):
            self.assertEqual(ui._read_key(editing=True), "ENTER")


if __name__ == "__main__":
    unittest.main()
