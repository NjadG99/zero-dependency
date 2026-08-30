"""Launch the terminal spreadsheet, with a Windows-safe plain-text fallback."""
from __future__ import annotations

import argparse
from pathlib import Path

from src.sheet import Sheet
from src.storage import load, save


def text_mode(sheet: Sheet) -> None:
    print("Plain mode. Enter A1=42 or B1==SUM(A1:A2); blank line exits.")
    while True:
        line = input("> ").strip()
        if not line:
            return
        address, separator, source = line.partition("=")
        if not separator:
            print("Expected CELL=VALUE")
            continue
        try:
            sheet.set_cell(address, source)
            print(f"{address.upper()} -> {sheet.get_value(address)}")
        except ValueError as exc:
            print(f"Error: {exc}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Hand-built spreadsheet formula engine")
    parser.add_argument("file", nargs="?", default="sheet.txt", help="custom line-format sheet file")
    parser.add_argument("--text", action="store_true", help="use plain-text UI instead of curses")
    args = parser.parse_args()
    sheet, path = Sheet(), Path(args.file)
    if path.exists():
        load(sheet, path)
    if args.text:
        text_mode(sheet)
        save(sheet, path)
        return
    try:
        from src.ui import SpreadsheetUI
    except ModuleNotFoundError as exc:
        # Windows raises for the native `_curses` extension, not for the
        # `curses` wrapper module itself. Use our standard-library ANSI grid.
        if exc.name in {"curses", "_curses"}:
            from tui import TerminalUI
            try:
                TerminalUI(sheet, str(path)).run()
            except RuntimeError as tui_error:
                print(f"Live terminal UI unavailable ({tui_error}); starting plain-text fallback.")
                text_mode(sheet)
                save(sheet, path)
            return
        raise
    SpreadsheetUI(sheet, str(path)).run()


if __name__ == "__main__":
    main()
