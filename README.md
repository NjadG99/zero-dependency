# LATTICE: A Spreadsheet Engine, Built from Scratch

A zero-dependency, single-sheet spreadsheet formula engine built entirely from Python's standard library. No third-party packages. Not even `csv` or `curses` (Windows fallback included).

## Features

- **Hand-written recursive-descent parser** with full operator precedence (arithmetic, comparison, string concatenation `&`)
- **AST evaluator** with 9 built-in functions: `SUM`, `AVERAGE`, `MIN`, `MAX`, `COUNT`, `IF`, `CONCAT`, `LEN`, `UPPER`, `LOWER`
- **Dependency graph** with bidirectional edges + Kahn's algorithm for topological sorting
- **Single-pass cycle detection** — O(V+E) instead of O(N²) per-cell checks
- **True incremental recalculation** — only affected transitive dependents re-evaluate
- **Explicit `#CIRCULAR!` errors** — no silent fallbacks
- **String literals** with escape sequences (`\n`, `\t`, `\\`, `\"`) and `&` concatenation
- **RFC 4180 CSV import/export** — hand-rolled parser, no `csv` module
- **Terminal UI** (curses + ANSI fallback) with help overlay, undo, CSV I/O
- **Custom line-format storage** — one `A1=source` record per line
- **Zero dependencies** — standard library only (verified by `check_deps.py`)

## Project Structure

```
src/          # Modular source code (12 files)
tests/        # 72 unit tests (all passing)
requirements.txt  # Empty — stdlib only
spreadsheet.py    # Single-file distribution (+5 bonus)
spreadsheet.pyz   # Distributable zipapp
```

## Quick Start

```bash
# Build the distributable zipapp
python src/build.py

# Run the terminal UI (curses on Linux/macOS, ANSI on Windows)
python -m src.app

# Run with a specific file
python -m src.app demo.sheet

# Plain-text mode (no curses/ANSI)
python -m src.app --text

# Run all tests
python -m unittest discover -s tests -v

# Verify zero dependencies
python check_deps.py
```

## Controls

| Key | Action |
|-----|--------|
| Arrows | Navigate cells |
| Enter / `e` | Edit cell |
| Esc | Cancel edit |
| `?` | Toggle help overlay |
| `u` / `U` / Ctrl+Z | Undo |
| Ctrl+S | Save |
| Ctrl+O | Load |
| Ctrl+I | Import CSV |
| Ctrl+E | Export CSV |
| Ctrl+Q | Quit |

## Formula Syntax

```
A1=42                    # Literal number
B1=Hello                 # Literal string
C1==A1+B1                # Arithmetic
D1==SUM(A1:A10)          # Range function
E1=="Hello" & "World"    # String concat
F1==IF(A1>0, "pos", "neg")  # Conditional
```

Custom format: one `CELL=source` line per record. The first `=` separates address from source, preserving formula's leading `=` without JSON or parsing packages.

## Zero-Dependency Verification

```bash
python check_deps.py
# Output: "No third-party dependencies found."
```

`deps-proof.txt` contains the same verification output.

## Single-File Bonus

`spreadsheet.py` (1,553 lines) combines all modules into a genuine single-file implementation. Run directly:

```bash
python spreadsheet.py
python spreadsheet.py --text
```

Built as `spreadsheet.pyz` via `python -m zipapp`.

## Test Results

```
test_parser.py       15 tests  OK
test_evaluator.py    42 tests  OK
test_depgraph.py      9 tests  OK
test_integration.py   4 tests  OK
test_tui.py           2 tests  OK
--------------------
Total:               72 tests  OK
```

## Intentional Scope

One sheet only. No charts, styling, macros, external links, or broad string functions. Formula support covers arithmetic, cells/ranges, comparisons, string concatenation, 9 built-in functions, and spreadsheet errors (`#DIV/0!`, `#NAME?`, `#REF!`, `#VALUE!`, `#CIRCULAR!`, positioned parser errors).

`curses` is in the stdlib on Linux/macOS. On Windows, the launcher automatically switches to the built-in ANSI TUI (`src/tui.py`) — no `windows-curses` required.