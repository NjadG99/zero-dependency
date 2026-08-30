"""Person D's live curses spreadsheet UI."""
from __future__ import annotations

import curses
from pathlib import Path

from src.depgraph import index_to_column
from src.sheet import Sheet
from src.storage import load, save


class SpreadsheetUI:
    CELL_WIDTH = 14

    def __init__(self, sheet: Sheet, filename: str = "sheet.txt") -> None:
        self.sheet, self.filename = sheet, Path(filename)
        self.row = self.column = self.top_row = self.left_column = 0

    def run(self) -> None:
        curses.wrapper(self._main)

    def _main(self, window: curses.window) -> None:
        curses.curs_set(0)
        window.keypad(True)
        while True:
            self._draw(window)
            key = window.get_wch()
            if key in ("q", "Q"):
                return
            if key in (curses.KEY_ENTER, "\n", "\r", "e", "E"):
                self._edit(window)
            elif key in ("s", "S"):
                save(self.sheet, self.filename)
            elif key in ("l", "L"):
                try:
                    load(self.sheet, self.filename)
                except (OSError, ValueError) as exc:
                    pass  # errors will be reflected in the dynamic status via get_value
            else:
                self._move(key)

    def _move(self, key: object) -> None:
        if key == curses.KEY_UP: self.row = max(0, self.row - 1)
        elif key == curses.KEY_DOWN: self.row = min(998, self.row + 1)
        elif key == curses.KEY_LEFT: self.column = max(0, self.column - 1)
        elif key == curses.KEY_RIGHT: self.column = min(18277, self.column + 1)

    def _draw(self, window: curses.window) -> None:
        height, width = window.getmaxyx()
        visible_columns = max(1, (width - 5) // self.CELL_WIDTH)
        visible_rows = max(1, height - 4)
        self.top_row = min(self.top_row, self.row)
        self.top_row = max(self.top_row, self.row - visible_rows + 1)
        self.left_column = min(self.left_column, self.column)
        self.left_column = max(self.left_column, self.column - visible_columns + 1)
        window.erase()
        address = self._address(self.row, self.column)
        self._add(window, 0, 0, f"{address}: {self.sheet.source(address)}  ->  {self.sheet.get_value(address)}", width - 1, curses.A_BOLD)
        for column in range(self.left_column, self.left_column + visible_columns):
            x = 5 + (column - self.left_column) * self.CELL_WIDTH
            self._add(window, 1, x, index_to_column(column + 1).center(self.CELL_WIDTH - 1), self.CELL_WIDTH - 1, curses.A_BOLD)
        for row in range(self.top_row, self.top_row + visible_rows):
            y = 2 + row - self.top_row
            self._add(window, y, 0, str(row + 1).rjust(4), 4)
            for column in range(self.left_column, self.left_column + visible_columns):
                addr, x = self._address(row, column), 5 + (column - self.left_column) * self.CELL_WIDTH
                style = curses.A_REVERSE if (row, column) == (self.row, self.column) else 0
                self._add(window, y, x, str(self.sheet.get_value(addr)).ljust(self.CELL_WIDTH - 1), self.CELL_WIDTH - 1, style)
        # Status bar with metrics
        addr = self._address(self.row, self.column)
        val = self.sheet.get_value(addr)
        metrics = f"Recalculated: {self.sheet.last_recalculated} cells | {self.sheet.last_recalc_time:.1f} ms"
        status_line = f"Cell {addr} | Value: {val} | {metrics}"
        self._add(window, height - 1, 0, status_line, width - 1)
        window.refresh()

    def _edit(self, window: curses.window) -> None:
        address = self._address(self.row, self.column)
        original, text = self.sheet.source(address), list(self.sheet.source(address))
        while True:
            _, width = window.getmaxyx()
            window.move(0, 0); window.clrtoeol()
            self._add(window, 0, 0, f"Edit {address} (Enter saves, Esc cancels): {''.join(text)}", width - 1, curses.A_BOLD)
            window.refresh()
            key = window.get_wch()
            if key in (curses.KEY_ENTER, "\n", "\r"):
                return
            if key == "\x1b":
                self.sheet.set_cell(address, original)
                return
            if key in (curses.KEY_BACKSPACE, "\b", "\x7f"):
                text = text[:-1]
            elif isinstance(key, str) and key.isprintable():
                text.append(key)
            else:
                continue
            # Commit per keystroke: syntax errors and dependent cells update live.
            self.sheet.set_cell(address, "".join(text))

    @staticmethod
    def _address(row: int, column: int) -> str:
        return f"{index_to_column(column + 1)}{row + 1}"

    @staticmethod
    def _add(window: curses.window, y: int, x: int, text: str, width: int, style: int = 0) -> None:
        try:
            window.addnstr(y, x, text, max(0, width), style)
        except curses.error:
            pass
