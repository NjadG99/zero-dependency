"""Hand-rolled RFC 4180 CSV reader/writer — no csv module, no dependency."""
import re

_ADDR_RE = re.compile(r'^([A-Z]+)(\d+)$')


def col_row_to_addr(col: int, row: int) -> str:
    """1 -> 'A', 27 -> 'AA', etc."""
    letters = ''
    n = col
    while n > 0:
        n, rem = divmod(n - 1, 26)
        letters = chr(65 + rem) + letters
    return f'{letters}{row}'


def addr_to_col_row(addr: str) -> tuple[int, int]:
    """'AA10' -> (27, 10). Skip this if sheet.py/ui.py already has an equivalent —
    reuse that one instead of adding a second copy."""
    m = _ADDR_RE.match(addr)
    col_letters, row_str = m.group(1), m.group(2)
    col = 0
    for ch in col_letters:
        col = col * 26 + (ord(ch) - 64)
    return col, int(row_str)


def _format_value(v) -> str:
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def _csv_escape(field: str) -> str:
    if any(c in field for c in (',', '"', '\n', '\r')):
        return '"' + field.replace('"', '""') + '"'
    return field


def export_csv(sheet, path: str) -> None:
    """Writes every non-empty cell's computed value as a CSV grid."""
    max_row = max_col = 1
    for addr in sheet.cells:
        col, row = addr_to_col_row(addr)
        max_row, max_col = max(max_row, row), max(max_col, col)

    with open(path, 'w', newline='') as f:
        for row in range(1, max_row + 1):
            fields = []
            for col in range(1, max_col + 1):
                addr = col_row_to_addr(col, row)
                if addr in sheet.cells:
                    value = sheet.get_value(addr)
                    fields.append(_csv_escape(_format_value(value)))
                else:
                    fields.append('')
            f.write(','.join(fields) + '\r\n')


def parse_csv(text: str) -> list[list[str]]:
    """Character-level state machine. Handles quoted fields containing commas,
    embedded newlines, and doubled "" as an escaped quote — the actual RFC 4180
    edge cases, not just split(',')."""
    rows, row, field = [], [], []
    in_quotes = False
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if in_quotes:
            if c == '"':
                if i + 1 < n and text[i + 1] == '"':
                    field.append('"')
                    i += 2
                    continue
                in_quotes = False
                i += 1
                continue
            field.append(c)
            i += 1
            continue
        if c == '"':
            in_quotes = True
            i += 1
        elif c == ',':
            row.append(''.join(field)); field = []
            i += 1
        elif c in ('\r', '\n'):
            if c == '\r' and i + 1 < n and text[i + 1] == '\n':
                i += 1
            row.append(''.join(field)); field = []
            rows.append(row); row = []
            i += 1
        else:
            field.append(c)
            i += 1
    if field or row:
        row.append(''.join(field))
        rows.append(row)
    return rows


def import_csv(sheet, path: str) -> None:
    """Loads a CSV into the sheet starting at A1. Reuses sheet.set_cell, so any
    field starting with '=' is picked up as a live formula automatically."""
    with open(path, 'r', newline='') as f:
        text = f.read()
    for r_idx, row in enumerate(parse_csv(text), start=1):
        for c_idx, value in enumerate(row, start=1):
            if value == '':
                continue
            sheet.set_cell(col_row_to_addr(c_idx, r_idx), value)