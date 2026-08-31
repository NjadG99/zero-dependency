"""A dependency-free live terminal UI, including standard Windows Python.

Unlike curses, this uses ANSI escape sequences plus only standard-library
keyboard APIs. It is the default live UI when Windows has no `_curses` module.
"""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

from src.depgraph import index_to_column
from src.sheet import Sheet
from src.storage import load, save


# Help text for the overlay
HELP_TEXT = [
    "Arrows: move   Enter: edit cell   Esc: cancel edit",
    "Ctrl+S: save   Ctrl+O: open   Ctrl+E: export CSV   Ctrl+I: import CSV",
    "Ctrl+Z / u: undo   Ctrl+Q: quit   ?: toggle this help",
]


def draw_help_overlay() -> None:
    """Draw a help overlay using ANSI escape sequences."""
    # Save current cursor position
    sys.stdout.write("\x1b7")

    # Calculate dimensions
    box_h = len(HELP_TEXT) + 2
    box_w = max(len(line) for line in HELP_TEXT) + 4

    # Get terminal size
    width, height = shutil.get_terminal_size((100, 30))
    start_row = (height - box_h) // 2
    start_col = (width - box_w) // 2

    # Draw the box
    # Top border
    sys.stdout.write(f"\x1b[{start_row};{start_col}H+")
    sys.stdout.write("-" * (box_w - 2))
    sys.stdout.write("+")

    # Middle rows with help text
    for i, line in enumerate(HELP_TEXT):
        sys.stdout.write(f"\x1b[{start_row + 1 + i};{start_col}H| {line}")
        # Pad with spaces to fill the box width
        padding = " " * (box_w - 2 - len(line))
        sys.stdout.write(padding + "|")

    # Bottom border
    sys.stdout.write(f"\x1b[{start_row + box_h};{start_col}H+")
    sys.stdout.write("-" * (box_w - 2))
    sys.stdout.write("+")

    sys.stdout.flush()

    # Wait for any key press
    try:
        if os.name == "nt":
            import msvcrt
            msvcrt.getch()
        else:
            import termios
            import tty
            fd = sys.stdin.fileno()
            old_settings = termios.tcgetattr(fd)
            try:
                tty.setraw(fd)
                sys.stdin.read(1)
            finally:
                termios.tcsetattr(fd, termios.TCSADRAIN, old_settings)
    except Exception:
        pass  # If we can't read a key, just continue

    # Restore cursor position and clear the overlay by redrawing the screen
    sys.stdout.write("\x1b8\x1b[2J")
    sys.stdout.flush()


class TerminalUI:
    CELL_WIDTH = 13

    def __init__(self, sheet: Sheet, filename: str = "sheet.txt") -> None:
        self.sheet, self.filename = sheet, Path(filename)
        self.row = self.column = self.top_row = self.left_column = 0
        self._unix_terminal_state: list[object] | None = None

    def run(self) -> None:
        if not sys.stdin.isatty() or not sys.stdout.isatty():
            raise RuntimeError("a real terminal is required for the live UI")
        self._enter_terminal()
        try:
            while True:
                self._draw()
                key = self._read_key()
                if key == "QUIT":
                    return
                if key in {"ENTER", "EDIT"}:
                    self._edit()
                elif key == "SAVE":
                    self._save()
                elif key == "LOAD":
                    self._load()
                elif key == "HELP":
                    draw_help_overlay()
                    # After help overlay closes, redraw the screen
                    continue
                elif key == "EXPORT_CSV":
                    self._prompt_and_export_csv()
                elif key == "IMPORT_CSV":
                    self._prompt_and_import_csv()
                else:
                    self._move(key)
        finally:
            self._leave_terminal()

    # -- terminal and keyboard -----------------------------------------

    def _enter_terminal(self) -> None:
        if os.name == "nt":
            self._enable_windows_ansi()
        else:
            import termios
            import tty
            self._unix_terminal_state = termios.tcgetattr(sys.stdin.fileno())
            tty.setcbreak(sys.stdin.fileno())
        # Alternate screen keeps normal command output intact after q.
        self._write("\x1b[?1049h\x1b[?25l\x1b[2J")

    def _leave_terminal(self) -> None:
        if self._unix_terminal_state is not None:
            import termios
            termios.tcsetattr(sys.stdin.fileno(), termios.TCSADRAIN, self._unix_terminal_state)
        self._write("\x1b[?25h\x1b[?1049l")

    @staticmethod
    def _enable_windows_ansi() -> None:
        """Enable VT output in legacy Windows consoles when possible."""
        import ctypes
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-11)  # STD_OUTPUT_HANDLE
        mode = ctypes.c_uint32()
        if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            kernel32.SetConsoleMode(handle, mode.value | 0x0004)  # ENABLE_VT_PROCESSING

    @staticmethod
    def _write(text: str) -> None:
        sys.stdout.write(text)
        sys.stdout.flush()

    def _read_key(self, *, editing: bool = False) -> str:
        if os.name == "nt":
            import msvcrt
            key = msvcrt.getwch()
            if key in ("\x00", "\xe0"):
                return {"H": "UP", "P": "DOWN", "K": "LEFT", "M": "RIGHT"}.get(msvcrt.getwch(), "")
        else:
            import os as unix_os
            import select
            key = unix_os.read(sys.stdin.fileno(), 1).decode(errors="ignore")
            if key == "\x1b" and select.select([sys.stdin], [], [], 0.03)[0]:
                key += unix_os.read(sys.stdin.fileno(), 2).decode(errors="ignore")
                return {"\x1b[A": "UP", "\x1b[B": "DOWN", "\x1b[D": "LEFT", "\x1b[C": "RIGHT"}.get(key, "ESC")
        if key in ("\r", "\n"):
            return "ENTER"
        if key == "\x1b":
            return "ESC"
        if key in ("\x08", "\x7f"):
            return "BACKSPACE"
        # Save/load/edit/quit are navigation-mode shortcuts only. In edit mode
        # they must stay ordinary text characters, otherwise `SUM` becomes
        # `UM` and evaluates as an unknown function.
        if not editing:
            if key in ("q", "Q", "\x11"):
                return "QUIT"
            if key in ("e", "E"):
                return "EDIT"
            if key in ("s", "S", "\x13"):
                return "SAVE"
            if key in ("l", "L", "\x0f"):
                return "LOAD"
            if key == "\x05":  # Ctrl+E
                return "EXPORT_CSV"
            if key == "\x09":  # Ctrl+I
                return "IMPORT_CSV"
            if key == "?":
                return "HELP"
        return key

    # -- rendering -------------------------------------------------------

    def _draw(self, edit_text: str | None = None) -> None:
        width, height = shutil.get_terminal_size((100, 30))
        visible_columns = max(1, (width - 5) // self.CELL_WIDTH)
        visible_rows = max(1, height - 4)
        self.top_row = min(self.top_row, self.row)
        self.top_row = max(self.top_row, self.row - visible_rows + 1)
        self.left_column = min(self.left_column, self.column)
        self.left_column = max(self.left_column, self.column - visible_columns + 1)

        address = self._address(self.row, self.column)
        if edit_text is None:
            bar = f" {address}  {self.sheet.source(address)}  ->  {self.sheet.get_value(address)}"
        else:
            bar = f" EDIT {address}: {edit_text}_"
        lines = [self._fit(bar, width), "    |" + "|".join(self._fit(index_to_column(col + 1).center(self.CELL_WIDTH - 1), self.CELL_WIDTH - 1) for col in range(self.left_column, self.left_column + visible_columns))]
        for row in range(self.top_row, self.top_row + visible_rows):
            cells = []
            for col in range(self.left_column, self.left_column + visible_columns):
                value = str(self.sheet.get_value(self._address(row, col)))
                if (row, col) == (self.row, self.column):
                    value = f"[{value[:self.CELL_WIDTH - 3]}]"
                cells.append(self._fit(value, self.CELL_WIDTH - 1))
            lines.append(f"{row + 1:>3} |" + "|".join(cells))
        # Status bar with metrics
        addr = self._address(self.row, self.column)
        val = self.sheet.get_value(addr)
        metrics = f"Recalculated: {self.sheet.last_recalculated} cells | {self.sheet.last_recalc_time:.1f} ms"
        status_line = f"Cell {addr} | Value: {val} | {metrics}"
        lines.append(self._fit(status_line, width))
        self._write("\x1b[H\x1b[2J" + "\n".join(lines))

    @staticmethod
    def _fit(value: str, width: int) -> str:
        return value[:max(0, width)].ljust(max(0, width))

    @staticmethod
    def _address(row: int, column: int) -> str:
        return f"{index_to_column(column + 1)}{row + 1}"

    # -- commands --------------------------------------------------------

    def _move(self, key: str) -> None:
        if key == "UP": self.row = max(0, self.row - 1)
        elif key == "DOWN": self.row = min(998, self.row + 1)
        elif key == "LEFT": self.column = max(0, self.column - 1)
        elif key == "RIGHT": self.column = min(18277, self.column + 1)

    def _edit(self) -> None:
        address = self._address(self.row, self.column)
        original, text = self.sheet.source(address), list(self.sheet.source(address))
        while True:
            self._draw("".join(text))
            key = self._read_key(editing=True)
            if key == "ENTER":
                return
            if key == "ESC":
                self.sheet.set_cell(address, original)
                return
            if key == "BACKSPACE":
                text = text[:-1]
            elif len(key) == 1 and key.isprintable():
                text.append(key)
            else:
                continue
            # Update source and dependent values after every keystroke.
            self.sheet.set_cell(address, "".join(text))

    def _save(self) -> None:
        try:
            save(self.sheet, self.filename)
            self.status = f"Saved {self.filename}"
        except OSError as exc:
            self.status = f"Save error: {exc}"

    def _load(self) -> None:
        try:
            self.status = f"Loaded {load(self.sheet, self.filename)} cells from {self.filename}"
        except (OSError, ValueError) as exc:
            self.status = f"Load error: {exc}"

    def _prompt_and_import_csv(self) -> None:
        """Prompt for filename and import CSV."""
        self._leave_terminal()
        try:
            filename = input("Import CSV filename: ").strip()
            if filename:
                csv_io.import_csv(self.sheet, filename)
                self.status = f"Imported {filename}"
            else:
                self.status = "Import cancelled"
        except Exception as exc:
            self.status = f"Import error: {exc}"
        finally:
            self._enter_terminal()

    def _prompt_and_export_csv(self) -> None:
        """Prompt for filename and export CSV."""
        self._leave_terminal()
        try:
            filename = input("Export CSV filename: ").strip()
            if filename:
                csv_io.export_csv(self.sheet, filename)
                self.status = f"Exported {filename}"
            else:
                self.status = "Export cancelled"
        except Exception as exc:
            self.status = f"Export error: {exc}"
        finally:
            self._enter_terminal()
