# Hand-built Spreadsheet Formula Engine

This one-sheet spreadsheet is rebuilt from first principles: a hand-written
recursive-descent parser, AST evaluator, dependency graph, cycle detection,
incremental recalculation, terminal grid, and hand-written save format.

## Project Structure

```
src/          # Source code
tests/        # Unit tests
outputs/      # Built artifacts
```

## Run

```powershell
# Using Makefile (recommended)
make run

# Or directly
python src/app.py
python src/app.py demo.sheet
python src/app.py --text
python -m unittest discover -s tests -v
make build  # Creates outputs/spreadsheet.pyz
```

Arrows move; `Enter`/`e` edits; `Esc` cancels; `s` saves; `l` loads; `q`
quits. Edits commit per keystroke, so dependent formulas and parse errors
refresh live. The selected-cell bar shows source and calculated value.

The custom format is parsed by hand, with one record per line:

```text
A1=42
B1==SUM(A1:A5)
```

The first `=` separates address from source, preserving a formula's leading
`=` without JSON or parsing packages.

## Person D integration

`src/sheet.py` joins the parser, evaluator, and dependency graph. It stores source
separately from calculated values, preserves parser character positions, and
recalculates only the changed cell's transitive dependents.

`src/terminal_spreadsheet.py` was supplied as Person A's parser despite its name,
so it is intentionally unchanged. Person D's actual terminal UI is `src/ui.py`;
`src/app.py` is the launcher.

## Intentional scope

One sheet only: no charts, styling, macros, external links, or broad string
functions. Formula support covers arithmetic, cells/ranges, `SUM`, `AVERAGE`,
`MIN`, `MAX`, `IF`, and `COUNT`, plus `#DIV/0!`, `#NAME?`, `#REF!`,
`#CIRCULAR!`, and positioned parser errors.

`curses` is built into Python on Linux/macOS, but not standard Windows Python.
On Windows, `src/app.py` automatically switches to the built-in ANSI TUI in
`src/tui.py`; it uses only the standard library. `--text` remains available for
non-interactive environments. Installing optional `windows-curses` uses the
same feature set through the curses UI instead.
