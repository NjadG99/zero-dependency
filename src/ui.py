"""Person D's live curses spreadsheet UI."""
from __future__ import annotations

import curses
from pathlib import Path

from src.depgraph import index_to_column
from src.sheet import Sheet
from src.storage import load, save
from src import csv_io


# Help text for the overlay
HELP_TEXT = [
    "Arrows: move   Enter: edit cell   Esc: cancel edit",
    "Ctrl+S: save   Ctrl+O: open   Ctrl+E: export CSV   Ctrl+I: import CSV",
    "Ctrl+Z / u: undo   Ctrl+Q: quit   ?: toggle this help",
]


def draw_help_overlay(window: curses.window) -> None:
    """Draw a help overlay box in the center of the screen."""
    h, w = window.getmaxyx()
    box_h = len(HELP_TEXT) + 2
    box_w = max(len(line) for line in HELP_TEXT) + 4
    win = curses.newwin(box_h, box_w, (h - box_h) // 2, (w - box_w) // 2)
    win.box()
    for i, line in enumerate(HELP_TEXT):
        win.addstr(i + 1, 2, line)
    win.refresh()
    win.getch()   # any key closes it
    del win  # Delete the window to free resources


# --- Undo functionality ---
_undo_stack: list[tuple[str, str | None]] = []
_UNDO_LIMIT = 200


def commit_edit(sheet: Sheet, addr: str, new_raw_input: str) -> None:
    """Call this from your existing 'user pressed Enter on the formula bar' handler,
    instead of calling sheet.set_cell directly."""
    prev = sheet.get_raw(addr)
    _undo_stack.append((addr, prev))
    if len(_undo_stack) > _UNDO_LIMIT:
        _undo_stack.pop(0)
    sheet.set_cell(addr, new_raw_input)


def undo(sheet: Sheet) -> bool:
    if not _undo_stack:
        return False
    addr, prev_raw = _undo_stack.pop()
    if prev_raw is None:
        sheet.clear_cell(addr)      # cell didn't exist before this edit — remove it
    else:
        sheet.set_cell(addr, prev_raw)   # restore previous formula/value, recalculates normally
    return True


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
            elif key in (curses.KEY_ENTER, "\n", "\r", "e", "E"):
                self._edit(window)
            elif key in ("s", "S", "\x13"):  # Ctrl+S
                save(self.sheet, self.filename)
            elif key in ("l", "L", "\x0f"):  # Ctrl+O
                try:
                    load(self.sheet, self.filename)
                except (OSError, ValueError) as exc:
                    pass  # errors will be reflected in the dynamic status via get_value
            elif key == "/":  # CSV Import
                self._prompt_and_import_csv(window)
            elif key == "\x05":  # Ctrl+E - CSV Export
                self._prompt_and_export_csv(window)
            elif key == "\x09":  # Ctrl+I - CSV Import
                self._prompt_and_import_csv(window)
            elif key == "?":  # Help overlay
                draw_help_overlay(window)
            elif key in ("u", "U", "\x1a"):  # Undo (Ctrl+Z or u/U)
                if undo(self.sheet):
                    pass  # Success - silent
                else:
                    pass  # Nothing to undo - could show a message
            elif key == "\x11":  # Ctrl+Q - Quit
                return
            else:
                self._move(key)

    def _move(self, key: object) -> None:
        if key == curses.KEY_UP: self.row = max(0, self.row - 1)
        elif key == curses.KEY_DOWN: self.row = min(998, self.row + 1)
        elif key == curses.KEY_LEFT: self.column = max(0, self.column - 1)
        elif key == curses.KEY_RIGHT: self.column = min(18277, self.column + 1)

    def _prompt_and_import_csv(self, window: curses.window) -> None:
        """Prompt for filename and import CSV."""
        curses.echo()
        _, width = window.getmaxyx()
        window.addstr(0, 0, "Import CSV filename: ")
        window.clrtoeol()
        window.refresh()
        try:
            filename = window.getstr(0, 22, width - 22).decode('utf-8')
            if filename.strip():
                csv_io.import_csv(self.sheet, filename.strip())
        except Exception:
            pass  # Ignore errors for now
        finally:
            curses.noecho()
            window.refresh()

    def _prompt_and_export_csv(self, window: curses.window) -> None:
        """Prompt for filename and export CSV."""
        curses.echo()
        _, width = window.getmaxyx()
        window.addstr(0, 0, "Export CSV filename: ")
        window.clrtoeol()
        window.refresh()
        try:
            filename = window.getstr(0, 22, width - 22).decode('utf-8')
            if filename.strip():
                csv_io.export_csv(self.sheet, filename.strip())
        except Exception:
            pass  # Ignore errors for now
        finally:
            curses.noecho()
            window.refresh()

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
                commit_edit(self.sheet, address, "".join(text))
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
            commit_edit(self.sheet, address, "".join(text))

    @staticmethod
    def _address(row: int, column: int) -> str:
        return f"{index_to_column(column + 1)}{row + 1}"

    @staticmethod
    def _add(window: curses.window, y: int, x: int, text: str, width: int, style: int = 0) -> None:
        try:
            window.addnstr(y, x, text, max(0, width), style)
        except curses.error:
            pass
