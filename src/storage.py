"""Person D's hand-written persistence: one `A1=<source>` record per line."""
from __future__ import annotations

from pathlib import Path

from src.sheet import Sheet


def save(sheet: Sheet, path: str | Path) -> None:
    lines = [f"{address}={sheet.cells[address]}" for address in sorted(sheet.cells, key=_sort_key)]
    Path(path).write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")


def load(sheet: Sheet, path: str | Path) -> int:
    records: list[tuple[str, str]] = []
    for line_number, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), start=1):
        if not line or line.startswith("#"):
            continue
        address, separator, source = line.partition("=")
        if not separator:
            raise ValueError(f"line {line_number}: expected CELL=VALUE")
        try:
            records.append((sheet._address(address), source))
        except ValueError as exc:
            raise ValueError(f"line {line_number}: {exc}") from exc
    sheet.replace_cells(records)
    return len(records)


def _sort_key(address: str) -> tuple[int, int]:
    letters = "".join(char for char in address if char.isalpha())
    row = int("".join(char for char in address if char.isdigit()))
    column = 0
    for char in letters:
        column = column * 26 + ord(char) - ord("A") + 1
    return row, column
