# Standard Library Substitutions

This documents every instance where we used Python standard library functionality instead of third-party packages that would typically be used for this project.

## Parser Components
- **formulas / pycel** → Hand-written tokenizer + recursive-descent parser + evaluator
  - Used `re` module for regex-based tokenization instead of `pyparsing` or `lark`
  - Implemented our own AST node classes and visitor pattern instead of relying on parser generator libraries
  - Used `dataclasses` for immutable AST nodes instead of custom classes or external libraries

## Dependency Management
- **networkx** → Hand-rolled DependencyGraph with DFS cycle detection and Kahn's topological sort
  - Implemented our own dependency graph algorithms instead of using `networkx`
  - Used standard `collections.deque` for BFS/DFS operations
  - Implemented cycle detection with DFS using standard library sets and dicts

## Formula Evaluation
- **pyparsing / lark** → Hand-written recursive descent, no grammar DSL
  - Built our own parser using token stream and recursive descent methods
  - Used `re` module for lexical analysis instead of external lexer generators
  - Implemented operator precedence handling manually instead of using parser combinators

## Persistence
- **json/pickle** → Custom line-based text format, hand-parsed
  - Used standard `pathlib.Path` for file operations instead of JSON/pickle serialization
  - Implemented our own simple `address=value` format with manual parsing
  - Used `str.partition()` and string manipulation instead of JSON parsers

## Data Interchange
- **csv module** → Hand-rolled RFC 4180 reader/writer (state machine, handles quoted fields with embedded commas/newlines and doubled-quote escaping)
  - Implemented character-level state machine parser that handles all RFC 4180 edge cases
  - Custom writer that properly quotes fields containing special characters
  - No dependency on Python's built-in `csv` module
  - Exports computed values (not formulas) to match Excel/Sheets behavior

## Terminal UI
- **rich / textual / blessed** → stdlib `curses` with raw ANSI fallback
  - Used Python's built-in `curses` module for Linux/macOS terminal UI
  - Implemented ANSI escape sequence handling for Windows fallback using only `os`, `sys`, `shutil`
  - Used `shutil.get_terminal_size()` for terminal dimensions instead of external libraries
  - Handled keyboard input using standard `msvcrt` (Windows) and `termios`/`tty` (Unix)

## Testing
- **pytest** → stdlib `unittest`
  - Used Python's built-in `unittest` framework for all tests
  - Used `unittest.TestCase` and standard assertions instead of pytest features
  - Used `tempfile.TemporaryDirectory()` for test isolation instead of pytest fixtures

## Color/Styling
- **colorama** → Raw ANSI escapes for cell highlighting
  - Used direct ANSI escape sequences (`\x1b[` codes) for text styling instead of colorama
  - Handled color/reset sequences manually in both curses and ANSI UIs
  - Used standard library string formatting for styling instead of external color libraries

## Argument Parsing
- **click/typer** → stdlib `argparse`
  - Used Python's built-in `argparse` module for command-line argument parsing
  - Implemented `--text` flag and file argument using standard argparse patterns
  - Used `ArgumentParser.add_argument()` with appropriate types and help text

## Utilities
- **openpyxl/xlrd** → Deliberately not attempting .xlsx compatibility; our own format instead
  - Chose to implement our own simple text format rather than parse complex Excel formats
  - Used standard file I/O (`Path.read_text()`, `Path.write_text()`) instead of spreadsheet libraries
  - Implemented our own cell address parsing and normalization instead of relying on spreadsheet utilities

## Build Process
- **pexit / pyinstaller** → stdlib `zipapp`
  - Used Python's built-in `zipapp` module to create single-file executable
  - Used `pathlib.Path` for file operations instead of external build tools
  - Used standard library only for creating distributable artifact

## Mathematical Operations
- **numpy** → Built-in Python arithmetic and math operations
  - Used Python's built-in `float` and `int` types for numeric calculations
  - Used `**` operator for exponentiation instead of numpy.power
  - Implemented our own mathematical functions using standard library only

## Error Handling
- **blinker / toolz** → Custom error constants and propagation
  - Defined our own error constants as strings instead of using external error handling libraries
  - Implemented error checking and propagation using standard conditional logic
  - Used `isinstance()` and string matching for error detection instead of external utilities

## Collections
- **more-itertoolz** → Standard library itertools and collections
  - Used standard `dict`, `set`, `list` for data structures instead of external utilities
  - Used `sorted()` and `reversed()` built-ins instead of external sorting utilities
  - Used standard library `collections.deque` for queue operations instead of external alternatives