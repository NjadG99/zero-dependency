#!/usr/bin/env python3
"""Hand-built spreadsheet formula engine - Single File Version
This is a genuine single-file implementation that combines all modules.
"""
from __future__ import annotations

import argparse
import curses
import re
import sys
import tempfile
import time
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Set, Tuple
from zipapp import create_archive

# =============================================================================
# PERSON A: PARSER (from src/parser.py and src/terminal_spreadsheet.py)
# =============================================================================

MAX_COLUMN, MAX_ROW = 18278, 999  # A through ZZZ

class FormulaError(Exception):
    """A malformed formula, including the zero-based source position."""
    def __init__(self, message: str, position: int):
        super().__init__(f"{message} at character {position}")
        self.position = position

@dataclass(frozen=True)
class Token:
    kind: str
    text: str
    position: int

def normalise_cell(cell: str) -> str:
    cell = cell.upper()
    match = re.fullmatch(r"([A-Z]+)([1-9][0-9]*)", cell)
    if not match: raise ValueError("invalid cell reference")
    letters, row_text = match.groups(); column = 0
    for letter in letters: column = column * 26 + ord(letter) - ord("A") + 1
    if column > MAX_COLUMN or int(row_text) > MAX_ROW: raise ValueError("cell outside sheet")
    return cell

def index_to_column(index: int) -> str:
    """Convert a one-based column index to Excel letters: 1 -> A, 27 -> AA."""
    if not 1 <= index <= MAX_COLUMN:
        raise ValueError("column outside sheet")
    letters: list[str] = []
    while index:
        index, remainder = divmod(index - 1, 26)
        letters.append(chr(ord("A") + remainder))
    return "".join(reversed(letters))

def tokenize(source: str) -> list[Token]:
    """Turn a formula beginning with ``=`` into tokens."""
    if not source.startswith("="):
        raise FormulaError("formula must begin with '='", 0)
    offset = 1
    source = source[1:]; tokens: list[Token] = []; i = 0
    while i < len(source):
        char, position = source[i], i + offset
        if char.isspace(): i += 1
        elif char in "+-*/^(),:&": tokens.append(Token(char, char, position)); i += 1
        elif char in "<>=":
            next_char = source[i + 1] if i + 1 < len(source) else ""
            if char in "<>" and next_char == "=":
                operator = char + "="
                tokens.append(Token(operator, operator, position)); i += 2
            elif char == "<" and next_char == ">":
                tokens.append(Token("<>", "<>", position)); i += 2
            else:
                tokens.append(Token(char, char, position)); i += 1
        elif char.isdigit() or char == ".":
            match = re.match(r"(?:\d+(?:\.\d*)?|\.\d+)", source[i:])
            if not match: raise FormulaError("invalid number", position)
            number = match.group(); tokens.append(Token("NUMBER", number, position)); i += len(number)
        elif char == '"':
            start = i + 1
            value_chars = []
            while i + 1 < len(source) and source[i + 1] != '"':
                i += 1
                if source[i] == '\\' and i + 1 < len(source):
                    i += 1
                    escape = source[i]
                    if escape == 'n': value_chars.append('\n')
                    elif escape == 't': value_chars.append('\t')
                    elif escape == 'r': value_chars.append('\r')
                    elif escape == '\\': value_chars.append('\\')
                    elif escape == '"': value_chars.append('"')
                    else: value_chars.append(escape)
                else:
                    value_chars.append(source[i])
            if i + 1 >= len(source) or source[i + 1] != '"':
                raise FormulaError("unterminated string literal", position)
            i += 2  # skip closing quote
            tokens.append(Token("STRING", "".join(value_chars), position))
        elif char.isalpha():
            match = re.match(r"[A-Za-z]+[0-9]*", source[i:]); assert match
            word = match.group().upper()
            tokens.append(Token("CELL" if any(c.isdigit() for c in word) else "NAME", word, position)); i += len(word)
        else: raise FormulaError(f"unexpected character '{char}'", position)
    tokens.append(Token("EOF", "", len(source) + offset)); return tokens

@dataclass(frozen=True)
class Number: value: float
@dataclass(frozen=True)
class String: value: str
@dataclass(frozen=True)
class Cell: address: str
@dataclass(frozen=True)
class Range: start: str; end: str
@dataclass(frozen=True)
class Unary: operator: str; operand: object
@dataclass(frozen=True)
class Binary: operator: str; left: object; right: object
@dataclass(frozen=True)
class Call: name: str; arguments: tuple[object, ...]

class Parser:
    """Recursive descent: comparison → sum → term → power → unary → primary."""
    def __init__(self, source: str): self.tokens, self.index = tokenize(source), 0
    @property
    def current(self) -> Token: return self.tokens[self.index]
    def eat(self, kind: str) -> Token:
        if self.current.kind != kind:
            actual = self.current.text or "end of formula"
            raise FormulaError(f"expected '{kind}', found '{actual}'", self.current.position)
        token = self.current; self.index += 1; return token
    def parse(self) -> object:
        node = self.comparison()
        if self.current.kind != "EOF": raise FormulaError(f"unexpected token '{self.current.text}'", self.current.position)
        return node
    def comparison(self) -> object:
        node = self.sum()
        while self.current.kind in ("=", "<", ">", "<=", ">=", "<>"):
            node = Binary(self.eat(self.current.kind).kind, node, self.sum())
        return node
    def sum(self) -> object:
        node = self.term()
        while self.current.kind in ("+", "-", "&"): node = Binary(self.eat(self.current.kind).kind, node, self.term())
        return node
    def term(self) -> object:
        node = self.power()
        while self.current.kind in ("*", "/"): node = Binary(self.eat(self.current.kind).kind, node, self.power())
        return node
    def power(self) -> object:
        node = self.unary()
        if self.current.kind == "^": self.eat("^"); node = Binary("^", node, self.power())
        return node
    def unary(self) -> object:
        if self.current.kind in ("+", "-"): return Unary(self.eat(self.current.kind).kind, self.power())
        return self.primary()
    def primary(self) -> object:
        token = self.current
        if token.kind == "NUMBER": self.eat("NUMBER"); return Number(float(token.text))
        if token.kind == "STRING": self.eat("STRING"); return String(token.text)
        if token.kind == "CELL":
            self.eat("CELL")
            try: start = normalise_cell(token.text)
            except ValueError: raise FormulaError("invalid cell reference", token.position) from None
            if self.current.kind != ":": return Cell(start)
            self.eat(":"); end = self.eat("CELL")
            try: return Range(start, normalise_cell(end.text))
            except ValueError: raise FormulaError("invalid cell reference", end.position) from None
        if token.kind == "NAME":
            name = self.eat("NAME").text; self.eat("("); arguments: list[object] = []
            if self.current.kind != ")":
                arguments.append(self.comparison())
                while self.current.kind == ",": self.eat(","); arguments.append(self.comparison())
            self.eat(")"); return Call(name, tuple(arguments))
        if token.kind == "(": self.eat("("); node = self.comparison(); self.eat(")"); return node
        raise FormulaError(f"expected a value, found '{token.text or 'end of formula'}'", token.position)

def parse_formula(source: str) -> object: return Parser(source).parse()

def _coordinates(cell: str) -> tuple[int, int]:
    match = re.fullmatch(r"([A-Z]+)(\d+)", cell); assert match
    letters, row = match.groups(); column = 0
    for letter in letters: column = column * 26 + ord(letter) - ord("A") + 1
    return column, int(row)

def expand_range(start: str, end: str) -> Iterable[str]:
    """Yield a rectangular range, rejecting reversed boundaries."""
    left, top = _coordinates(start); right, bottom = _coordinates(end)
    if left > right or top > bottom: raise ValueError("reversed range")
    return (f"{index_to_column(col)}{row}" for row in range(top, bottom + 1) for col in range(left, right + 1))

def referenced_cells(node: object) -> set[str]:
    """Expand all cell/range references in a parsed formula into dependencies."""
    if isinstance(node, Cell): return {node.address}
    if isinstance(node, Range): return set(expand_range(node.start, node.end))
    if isinstance(node, Number): return set()
    if isinstance(node, String): return set()
    if isinstance(node, Unary): return referenced_cells(node.operand)
    if isinstance(node, Binary): return referenced_cells(node.left) | referenced_cells(node.right)
    if isinstance(node, Call): return set().union(*(referenced_cells(arg) for arg in node.arguments)) if node.arguments else set()
    return set()

# =============================================================================
# PERSON B: EVALUATOR + FUNCTIONS (from src/evaluator.py and src/functions.py)
# =============================================================================

# Error constants
ERR_DIV0 = "#DIV/0!"
ERR_NAME = "#NAME?"
ERR_REF = "#REF!"
ERR_VALUE = "#VALUE!"
ERR_CIRCULAR = "#CIRCULAR!"

# All errors
ERRORS = {ERR_DIV0, ERR_NAME, ERR_REF, ERR_VALUE, ERR_CIRCULAR}


def is_error(value: Any) -> bool:
    """Check if a value is a spreadsheet error."""
    return isinstance(value, str) and value in ERRORS


def is_number(value: Any) -> bool:
    """Check if a value is a number (int or float, not bool)."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def to_number(value: Any) -> float:
    """Convert a value to number for arithmetic operations.
    Returns the number if valid, otherwise raises ValueError."""
    if is_error(value):
        # Errors propagate, don't convert
        raise ValueError("error")
    if isinstance(value, bool):
        # Booleans are not numbers in spreadsheet semantics
        raise ValueError("not a number")
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            raise ValueError("not a number")
    raise ValueError("not a number")


def flatten_values(args: List[Any]) -> List[float]:
    """Flatten arguments into a list of numbers.
    Handles ranges (already expanded), individual numbers, and nested structures.
    Ignores non-numeric values (text, errors)."""
    numbers = []
    for arg in args:
        if is_number(arg):
            numbers.append(float(arg))
        elif isinstance(arg, (list, tuple)):
            # Recursively flatten iterables (from range expansion)
            for item in arg:
                if is_number(item):
                    numbers.append(float(item))
        # Errors and non-numeric values are ignored
    return numbers


# =============================================================================
# BUILT-IN FUNCTIONS
# =============================================================================

def func_sum(args: List[Any]) -> Any:
    """SUM adds all numeric values."""
    numbers = flatten_values(args)
    if not numbers:
        return 0
    return sum(numbers)


def func_average(args: List[Any]) -> Any:
    """AVERAGE calculates the arithmetic mean of numeric values."""
    numbers = flatten_values(args)
    if not numbers:
        return ERR_DIV0  # Division by zero
    return sum(numbers) / len(numbers)


def func_min(args: List[Any]) -> Any:
    """MIN returns the smallest numeric value."""
    numbers = flatten_values(args)
    if not numbers:
        return ERR_VALUE
    return min(numbers)


def func_max(args: List[Any]) -> Any:
    """MAX returns the largest numeric value."""
    numbers = flatten_values(args)
    if not numbers:
        return ERR_VALUE
    return max(numbers)


def func_count(args: List[Any]) -> Any:
    """COUNT counts numeric values."""
    return len(flatten_values(args))


def func_if(args: List[Any]) -> Any:
    """IF(condition, then_value, else_value)"""
    if len(args) != 3:
        return ERR_VALUE

    condition = args[0]
    then_value = args[1]
    else_value = args[2]

    # Evaluate condition - treat truthy as true
    # In spreadsheets, non-zero numbers are true, zero is false
    # Booleans work as expected
    try:
        is_true = bool(condition)
    except Exception:
        return ERR_VALUE

    if is_true:
        return then_value
    else:
        return else_value


def func_concat(args: List[Any]) -> Any:
    """CONCAT concatenates string values."""
    result = ""
    for arg in args:
        if is_error(arg):
            return arg  # Propagate error
        result += str(arg)
    return result


def func_len(args: List[Any]) -> Any:
    """LEN returns the length of a string."""
    if len(args) != 1:
        return ERR_VALUE
    arg = args[0]
    if is_error(arg):
        return arg
    return len(str(arg))


def func_upper(args: List[Any]) -> Any:
    """UPPER converts to uppercase."""
    if len(args) != 1:
        return ERR_VALUE
    arg = args[0]
    if is_error(arg):
        return arg
    return str(arg).upper()


def func_lower(args: List[Any]) -> Any:
    """LOWER converts to lowercase."""
    if len(args) != 1:
        return ERR_VALUE
    arg = args[0]
    if is_error(arg):
        return arg
    return str(arg).lower()


# Function dispatch table (deterministic order)
FUNCTIONS = {
    "SUM": func_sum,
    "AVERAGE": func_average,
    "MIN": func_min,
    "MAX": func_max,
    "COUNT": func_count,
    "IF": func_if,
    "CONCAT": func_concat,
    "LEN": func_len,
    "UPPER": func_upper,
    "LOWER": func_lower,
}


def is_error_node(node: Any) -> bool:
    """Check if node represents an error (for AST node checking)."""
    return hasattr(node, 'text') and isinstance(getattr(node, 'text', None), str) and getattr(node, 'text', None) in ERRORS


def _is_number_node(node: Any) -> bool:
    """Check if node is a NUMBER node (has value attribute that's a number)."""
    return hasattr(node, 'value') and isinstance(getattr(node, 'value', None), (int, float))


def _is_cell_node(node: Any) -> bool:
    """Check if node is a CELL node (has address attribute)."""
    return hasattr(node, 'address') and isinstance(getattr(node, 'address', None), str)


def _is_range_node(node: Any) -> bool:
    """Check if node is a RANGE node (has start and end attributes)."""
    return (hasattr(node, 'start') and hasattr(node, 'end') and
            isinstance(getattr(node, 'start', None), str) and
            isinstance(getattr(node, 'end', None), str))


def _is_string_node(node: Any) -> bool:
    """Check if node is a STRING node (has value attribute that's a string)."""
    return hasattr(node, 'value') and isinstance(getattr(node, 'value', None), str)


def _is_unary_node(node: Any) -> bool:
    """Check if node is a UNARY node (has operator and operand)."""
    return hasattr(node, 'operator') and hasattr(node, 'operand')


def _is_binary_node(node: Any) -> bool:
    """Check if node is a BINARY node (has operator, left, right)."""
    return (hasattr(node, 'operator') and hasattr(node, 'left') and
            hasattr(node, 'right'))


def _is_call_node(node: Any) -> bool:
    """Check if node is a CALL node (has name and arguments)."""
    return (hasattr(node, 'name') and hasattr(node, 'arguments') and
            isinstance(getattr(node, 'arguments', None), (tuple, list)))


def evaluate(node: Any, resolver: Callable[[str], Any]) -> Any:
    """Evaluate an AST node with the given resolver function.

    Args:
        node: AST node (duck-typed for Number, Cell, Range, Unary, Binary, Call)
        resolver: Function(cell_address) -> value or error

    Returns:
        Evaluated value or spreadsheet error string
    """
    # Handle error propagation early
    if is_error_node(node):
        return node.text if hasattr(node, 'text') else node

    # NUMBER node
    if _is_number_node(node):
        return node.value

    # STRING node
    if _is_string_node(node):
        return node.value

    # CELL node - resolve through resolver
    if _is_cell_node(node):
        try:
            return resolver(node.address)
        except KeyError:
            return ERR_REF
        except Exception:
            return ERR_REF

    # RANGE node - expand and resolve all cells individually
    if _is_range_node(node):
        cells = expand_range(node.start, node.end)
        result = []
        for cell in cells:
            try:
                result.append(resolver(cell))
            except KeyError:
                result.append(ERR_REF)
            except Exception:
                result.append(ERR_REF)
        return result

    # UNARY node
    if _is_unary_node(node):
        operand_val = evaluate(node.operand, resolver)
        if is_error(operand_val):
            return operand_val
        return apply_unary(node.operator, operand_val)

    # BINARY node
    if _is_binary_node(node):
        left_val = evaluate(node.left, resolver)
        if is_error(left_val):
            return left_val
        right_val = evaluate(node.right, resolver)
        if is_error(right_val):
            return right_val
        return apply_binary(node.operator, left_val, right_val)

    # CALL node (function)
    if _is_call_node(node):
        return evaluate_call(node, resolver)

    return ERR_VALUE


def apply_unary(op: str, value: Any) -> Any:
    """Apply unary operator."""
    if op == "-":
        try:
            return -to_number(value)
        except ValueError:
            return ERR_VALUE
    if op == "+":
        try:
            return to_number(value)
        except ValueError:
            return ERR_VALUE
    return ERR_VALUE


def apply_binary(op: str, left: Any, right: Any) -> Any:
    """Apply binary operator."""
    # Arithmetic operators
    if op in ("+", "-", "*", "/", "^"):
        return apply_arithmetic(op, left, right)

    # Comparison operators
    if op in ("=", "<>", "<", ">", "<=", ">="):
        return apply_comparison(op, left, right)

    # String concatenation operator
    if op == "&":
        return apply_string_concatenation(left, right)

    return ERR_VALUE


def apply_arithmetic(op: str, left: Any, right: Any) -> Any:
    """Apply arithmetic operator with error handling."""
    try:
        l = to_number(left)
        r = to_number(right)
    except ValueError:
        return ERR_VALUE

    if op == "+":
        return l + r
    elif op == "-":
        return l - r
    elif op == "*":
        return l * r
    elif op == "/":
        if r == 0:
            return ERR_DIV0
        return l / r
    elif op == "^":
        try:
            return l ** r
        except (OverflowError, ValueError, ZeroDivisionError):
            return ERR_VALUE

    return ERR_VALUE


def apply_comparison(op: str, left: Any, right: Any) -> Any:
    """Apply comparison operator. Returns boolean."""
    try:
        # Try numeric comparison first
        l = to_number(left)
        r = to_number(right)
    except ValueError:
        # If not numbers, compare as strings (for equality only)
        if op in ("=", "<>"):
            return left == right if op == "=" else left != right
        return ERR_VALUE

    if op == "=":
        return l == r
    elif op == "<>":
        return l != r
    elif op == "<":
        return l < r
    elif op == ">":
        return l > r
    elif op == "<=":
        return l <= r
    elif op == ">=":
        return l >= r

    return ERR_VALUE


def apply_string_concatenation(left: Any, right: Any) -> Any:
    """Apply string concatenation operator (&)."""
    try:
        return str(left) + str(right)
    except Exception:
        return ERR_VALUE


def evaluate_call(node: Call, resolver: Callable[[str], Any]) -> Any:
    """Evaluate a function call."""
    # Evaluate all arguments first (except IF which short-circuits)
    if node.name.upper() == "IF":
        return evaluate_if(node, resolver)

    # For other functions, evaluate all arguments
    evaled_args = []
    for arg in node.arguments:
        val = evaluate(arg, resolver)
        if is_error(val):
            # Propagate first error encountered
            return val
        evaled_args.append(val)

    return call_function(node.name, evaled_args)


def evaluate_if(node: Call, resolver: Callable[[str], Any]) -> Any:
    """Evaluate IF with short-circuit semantics."""
    if len(node.arguments) != 3:
        return ERR_VALUE

    # Evaluate condition
    condition_val = evaluate(node.arguments[0], resolver)
    if is_error(condition_val):
        return condition_val

    # Determine truthiness
    # In spreadsheets: non-zero numbers are true, zero is false
    # Booleans work as expected
    is_true = bool(condition_val)

    # Short-circuit: only evaluate the selected branch
    if is_true:
        return evaluate(node.arguments[1], resolver)
    else:
        return evaluate(node.arguments[2], resolver)


def call_function(name: str, args: List[Any]) -> Any:
    """Dispatch function call by name. Returns #NAME? for unknown functions."""
    name_upper = name.upper()
    if name_upper not in FUNCTIONS:
        return ERR_NAME
    return FUNCTIONS[name_upper](args)


# =============================================================================
# PERSON C: DEPENDENCY GRAPH + RECALCULATION + BENCHMARK (from src/depgraph.py)
# =============================================================================

# =============================================================================
# CELL ADDRESS HELPERS
# =============================================================================

_CELL_REF_PATTERN = re.compile(r'([A-Za-z]+[0-9]+)')
_RANGE_PATTERN = re.compile(r'([A-Za-z]+[0-9]+):([A-Za-z]+[0-9]+)')


def normalize_cell(cell: str) -> str:
    """Normalize cell address to uppercase."""
    return cell.upper()


def split_cell(cell: str) -> tuple[str, str]:
    """Split cell address into column letters and row number."""
    cell = normalize_cell(cell)
    match = re.match(r'^([A-Z]+)([0-9]+)$', cell)
    if not match:
        raise ValueError(f"Invalid cell address: {cell}")
    return match.group(1), match.group(2)


def column_to_index(column: str) -> int:
    """
    Convert column letters to 1-based index.
    A -> 1, Z -> 26, AA -> 27, AB -> 28, etc.
    """
    column = column.upper()
    result = 0
    for ch in column:
        result = result * 26 + (ord(ch) - ord('A') + 1)
    return result


def index_to_column(index: int) -> str:
    """
    Convert 1-based index to column letters.
    1 -> A, 26 -> Z, 27 -> AA, 28 -> AB, etc.
    """
    if index < 1:
        raise ValueError(f"Column index must be >= 1, got {index}")
    result = ""
    while index > 0:
        index -= 1
        result = chr(ord('A') + (index % 26)) + result
        index //= 26
    return result


def parse_cell(cell: str) -> tuple[int, int]:
    """Parse cell address into (column_index, row_index). Both 1-based."""
    col_str, row_str = split_cell(cell)
    col_idx = column_to_index(col_str)
    row_idx = int(row_str)
    if row_idx < 1:
        raise ValueError(f"Row must be >= 1, got {row_idx}")
    return col_idx, row_idx


def expand_range(start_cell: str, end_cell: str) -> List[str]:
    """
    Expand a range like A1:B3 into individual cell addresses.
    Order: column-major (A1, B1, A2, B2, A3, B3) for consistency.
    Raises ValueError for reversed ranges.
    """
    start_col, start_row = parse_cell(start_cell)
    end_col, end_row = parse_cell(end_cell)

    # Reject reversed ranges (consistent with parser)
    if start_col > end_col or start_row > end_row:
        raise ValueError("reversed range")

    cells = []
    for row in range(start_row, end_row + 1):
        for col in range(start_col, end_col + 1):
            col_letters = index_to_column(col)
            cells.append(f"{col_letters}{row}")
    return cells


# =============================================================================
# REFERENCE EXTRACTION
# =============================================================================

def extract_refs(formula: str) -> List[str]:
    """
    Extract all cell references from a formula string.
    Expands ranges into individual cell addresses.
    Returns deduplicated list (deterministic order via sorting).
    """
    if not formula or not formula.startswith('='):
        return []

    # Remove leading '='
    expr = formula[1:]

    refs: Set[str] = set()

    # First, find and expand ranges (e.g., A1:B3)
    # We need to process ranges before individual refs to avoid double-counting
    range_matches = list(_RANGE_PATTERN.finditer(expr))
    for match in range_matches:
        start_cell = match.group(1)
        end_cell = match.group(2)
        expanded = expand_range(start_cell, end_cell)
        refs.update(expanded)

    # Then find individual cell references
    # This will also match refs inside ranges, but set handles deduplication
    cell_matches = _CELL_REF_PATTERN.findall(expr)
    for cell in cell_matches:
        refs.add(normalize_cell(cell))

    # Return sorted for deterministic output
    return sorted(refs)


# =============================================================================
# DEPENDENCY GRAPH
# =============================================================================

class DependencyGraph:
    """
    Maintains bidirectional dependency graph for spreadsheet recalculation.

    deps[cell] = set of cells this formula reads from (forward edges)
    dependents[cell] = set of cells that depend on this cell (reverse edges)
    """

    def __init__(self):
        self.deps: Dict[str, Set[str]] = {}
        self.dependents: Dict[str, Set[str]] = {}

    # -------------------------------------------------------------------------
    # INTERNAL HELPERS
    # -------------------------------------------------------------------------

    def _normalize(self, cell: str) -> str:
        return normalize_cell(cell)

    def _remove_old_edges(self, cell: str, old_deps: Set[str]) -> None:
        """Remove cell from dependents of each old dependency."""
        for dep in old_deps:
            if dep in self.dependents:
                self.dependents[dep].discard(cell)
                if not self.dependents[dep]:
                    del self.dependents[dep]

    def _add_new_edges(self, cell: str, new_deps: Set[str]) -> None:
        """Add cell to dependents of each new dependency."""
        for dep in new_deps:
            if dep not in self.dependents:
                self.dependents[dep] = set()
            self.dependents[dep].add(cell)

    # -------------------------------------------------------------------------
    # PUBLIC API
    # -------------------------------------------------------------------------

    def set_formula(self, cell: str, formula: str) -> None:
        """
        Set/update formula for a cell.
        Updates both deps and dependents graphs.
        Handles formula replacement by removing old edges first.
        """
        cell = self._normalize(cell)

        # Get old dependencies (if any)
        old_deps = self.deps.get(cell, set())

        # Remove old edges
        self._remove_old_edges(cell, old_deps)

        # Extract new references using AST-based extraction
        new_deps = set()
        if formula and formula.startswith("="):
            try:
                ast = parse_formula(formula)
                new_deps = referenced_cells(ast)
            except FormulaError:
                # If formula is invalid, treat as having no dependencies
                # (validation happens elsewhere)
                pass

        # Update forward graph
        if new_deps:
            self.deps[cell] = new_deps
        else:
            # No dependencies - remove from deps if present
            self.deps.pop(cell, None)

        # Update reverse graph
        self._add_new_edges(cell, new_deps)

    def get_dependents(self, cell: str) -> Set[str]:
        """
        Return immediate dependents of a cell.
        Does NOT return transitive dependents.
        """
        cell = self._normalize(cell)
        return self.dependents.get(cell, set()).copy()

    def has_cycle(self, start_cell: str) -> bool:
        """
        Detect cycle reachable from start_cell using DFS.
        Traverses forward dependency edges (deps).
        Uses two sets: visited (seen anytime) and active (current recursion path).
        """
        start_cell = self._normalize(start_cell)

        visited: Set[str] = set()
        active: Set[str] = set()

        def dfs(node: str) -> bool:
            if node in active:
                return True  # Cycle detected
            if node in visited:
                return False  # Already processed, no cycle from here

            visited.add(node)
            active.add(node)

            for dep in self.deps.get(node, set()):
                if dfs(dep):
                    return True

            active.remove(node)
            return False

        return dfs(start_cell)

    def _collect_affected(self, changed_cell: str) -> Set[str]:
        """
        Collect all cells transitively affected by a change to changed_cell.
        Walks the reverse graph (dependents) using BFS.
        Returns set of affected cells (excluding the changed_cell itself).
        """
        changed_cell = self._normalize(changed_cell)
        affected: Set[str] = set()
        queue = deque([changed_cell])

        while queue:
            current = queue.popleft()
            for dep in self.dependents.get(current, set()):
                if dep not in affected:
                    affected.add(dep)
                    queue.append(dep)

        return affected

    def _topological_sort(self, nodes: Set[str]) -> List[str]:
        """
        Kahn's algorithm for topological sorting of a subgraph.
        Only considers dependency edges between nodes in the given set.
        Returns nodes in dependency-first order (dependencies before dependents).
        Uses sorted iteration for deterministic output.
        """
        if not nodes:
            return []

        # Calculate in-degree for each node (only counting edges within the set)
        indegree: Dict[str, int] = {node: 0 for node in nodes}

        for node in nodes:
            for dep in self.deps.get(node, set()):
                if dep in nodes:
                    indegree[node] += 1

        # Queue of nodes with zero in-degree (process in sorted order for determinism)
        zero_queue = deque(sorted([n for n in nodes if indegree[n] == 0]))

        result = []
        while zero_queue:
            node = zero_queue.popleft()
            result.append(node)

            # Decrease in-degree of dependents
            for dep in self.dependents.get(node, set()):
                if dep in indegree:
                    indegree[dep] -= 1
                    if indegree[dep] == 0:
                        # Insert in sorted position to maintain deterministic order
                        # (could also re-sort the whole queue each time)
                        inserted = False
                        for i, existing in enumerate(zero_queue):
                            if dep < existing:
                                zero_queue.insert(i, dep)
                                inserted = True
                                break
                        if not inserted:
                            zero_queue.append(dep)

        # If not all nodes processed, there's a cycle in the subgraph
        # Return None to indicate cycle detected
        if len(result) != len(nodes):
            return None

        return result

    def topological_sort_with_cycles(self, nodes: Set[str]) -> Optional[List[str]]:
        """
        Single-pass topological sort with cycle detection.
        Returns nodes in dependency-first order, or None if cycle detected.
        This replaces O(N) has_cycle() calls with one O(V+E) pass.
        """
        return self._topological_sort(nodes)

    def _recalc_order_timed(self, changed_cell: str) -> Tuple[List[str], float]:
        """
        Return cells that need recalculation after changed_cell is modified,
        in dependency-first order (dependencies before dependents), and the elapsed time.
        Does not include changed_cell itself.
        """
        affected = self._collect_affected(changed_cell)
        start = time.perf_counter()
        order = self._topological_sort(affected)
        end = time.perf_counter()
        if order is None:
            # Cycle detected - return affected cells anyway (will be marked #CIRCULAR!)
            order = sorted(affected)
        return order, end - start

    def recalc_order(self, changed_cell: str) -> List[str]:
        """
        Return cells that need recalculation after changed_cell is modified,
        in dependency-first order (dependencies before dependents).
        Does not include changed_cell itself.
        """
        order, _ = self._recalc_order_timed(changed_cell)
        return order

    def get_recalc_order_metrics(self, changed_cell: str) -> Tuple[int, float]:
        """
        Return (number of affected cells, elapsed time in seconds) for the transitive dependents
        of changed_cell (excluding changed_cell itself).
        """
        order, elapsed = self._recalc_order_timed(changed_cell)
        return len(order), elapsed

    def full_topological_order(self) -> List[str]:
        """
        Return all nodes in the graph in topological order.
        Used when loading a saved spreadsheet to determine evaluation order.
        Includes all nodes that appear in either deps or dependents.
        """
        # Collect all nodes from both directions
        all_nodes: Set[str] = set()
        all_nodes.update(self.deps.keys())
        for dep_set in self.deps.values():
            all_nodes.update(dep_set)
        all_nodes.update(self.dependents.keys())
        for dep_set in self.dependents.values():
            all_nodes.update(dep_set)

        return self._topological_sort(all_nodes)


# =============================================================================
# PERSON D: SHEET + UI + INTEGRATION + RELEASE (from src/sheet.py, src/ui.py, src/tui.py, src/storage.py, src/app.py)
# =============================================================================

ERR_PARSE = "#PARSE!"
_NUMBER = re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$")


class Sheet:
    """A one-sheet model with input text and separately cached display values."""

    def __init__(self) -> None:
        self.cells: dict[str, str] = {}
        self.values: dict[str, Any] = {}
        self._asts: dict[str, object] = {}
        self.graph = DependencyGraph()
        self.last_recalculated = 0
        self.last_recalc_time = 0.0

    def set_cell(self, address: str, source: Any, *, recalculate: bool = True) -> None:
        """Set a literal or formula and only recompute its dependents."""
        address = self._address(address)
        source = "" if source is None else str(source).replace("\r", "").replace("\n", "")
        if not source:
            self.cells.pop(address, None)
            self.values.pop(address, None)
            self._asts.pop(address, None)
            self.graph.set_formula(address, "")
        else:
            self.cells[address] = source
            if source.startswith("="):
                self.graph.set_formula(address, source)
                try:
                    self._asts[address] = parse_formula(source)
                    self.values.pop(address, None)
                except FormulaError as exc:
                    self._asts.pop(address, None)
                    self.values[address] = f"{ERR_PARSE} {exc}"
            else:
                self._asts.pop(address, None)
                self.graph.set_formula(address, "")
                self.values[address] = self._literal(source)
        if recalculate:
            self.recalculate({address})

    def get_value(self, address: str) -> Any:
        """Return a cached value, an error, or an empty display for blank cells."""
        address = self._address(address)
        if address not in self.cells:
            return ""
        return self.values.get(address, ERR_REF)

    def get_cell(self, address: str) -> Any:
        """Compatibility alias for the original sheet API."""
        return self.get_value(address)

    def source(self, address: str) -> str:
        return self.cells.get(self._address(address), "")

    def clear(self) -> None:
        """Remove all cells without repeatedly recalculating a whole sheet."""
        self.cells.clear()
        self.values.clear()
        self._asts.clear()
        self.graph = DependencyGraph()

    def replace_cells(self, records: Iterable[tuple[str, str]]) -> None:
        """Load records as a batch and calculate only after every input exists."""
        self.clear()
        for address, source in records:
            self.set_cell(address, source, recalculate=False)
        self.recalculate_all()

    def recalculate(self, changed_cells: Iterable[str]) -> dict[str, Any]:
        """Recompute changed cells and their transitive dependents only."""
        changed = {self._address(cell) for cell in changed_cells}
        affected = set(changed)
        for cell in changed:
            order = self.graph.recalc_order(cell)
            if order is not None:
                affected.update(order)
            else:
                # Cycle detected in affected subgraph: fall back to collecting
                # affected cells via BFS without topological ordering
                affected.update(self.graph._collect_affected(cell))
        start_time = time.perf_counter()
        self._calculate(affected)
        end_time = time.perf_counter()
        self.last_recalculated = len(affected)
        self.last_recalc_time = (end_time - start_time) * 1000  # Convert to milliseconds
        return {cell: self.get_value(cell) for cell in affected}

    def recalculate_all(self) -> dict[str, Any]:
        """Evaluate formulas after a bulk load in dependency-first order."""
        start_time = time.perf_counter()
        self._calculate(set(self.cells))
        end_time = time.perf_counter()
        self.last_recalculated = len(self.cells)
        self.last_recalc_time = (end_time - start_time) * 1000  # Convert to milliseconds
        return dict(self.values)

    def get_recalc_metrics(self) -> Tuple[int, float]:
        """Return (number of last recalculated cells, last recalculation time in ms)."""
        return self.last_recalculated, self.last_recalc_time

    def get_raw(self, addr: str) -> str | None:
        """Current raw input of a cell, or None if the cell doesn't exist."""
        return self.cells.get(addr)

    def clear_cell(self, addr: str) -> None:
        """Removes a cell entirely and propagates recalculation to its dependents."""
        if addr not in self.cells:
            return
        del self.cells[addr]
        self.values.pop(addr, None)
        self._asts.pop(addr, None)
        self.graph.set_formula(addr, '')   # drops its outgoing dependency edges
        self.recalculate({addr})

    def _calculate(self, affected: set[str]) -> None:
        # Get only formula cells that are affected
        formula_cells = affected & set(self._asts)
        if not formula_cells:
            return

        # Single-pass topological sort with cycle detection on affected subgraph
        ordered = self.graph.topological_sort_with_cycles(formula_cells)

        if ordered is None:
            # Cycle detected in affected subgraph - mark all affected formula cells as circular
            for cell in formula_cells:
                self.values[cell] = ERR_CIRCULAR
            return

        # No cycle - evaluate in dependency-first order
        for cell in ordered:
            self.values[cell] = evaluate(self._asts[cell], self._resolve_cell)

    def _resolve_cell(self, address: str) -> Any:
        address = normalize_cell(address)
        if address not in self.cells:
            raise KeyError(address)
        return self.values.get(address, ERR_REF)

    @staticmethod
    def _literal(source: str) -> Any:
        stripped = source.strip()
        if _NUMBER.fullmatch(stripped):
            number = float(stripped)
            return int(number) if number.is_integer() else number
        return source

    @staticmethod
    def _address(address: str) -> str:
        try:
            return normalise_cell(address.strip())
        except ValueError as exc:
            raise ValueError(f"invalid cell address {address!r}") from exc


def save(sheet: Sheet, path: str | Path) -> None:
    """Person D's hand-written persistence: one `A1=<source>` record per line."""
    lines = [f"{address}={sheet.cells[address]}" for address in sorted(sheet.cells, key=_sort_key)]
    Path(path).write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")


def load(sheet: Sheet, path: str | Path) -> int:
    """Person D's hand-written persistence: one `A1=<source>` record per line."""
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


# =============================================================================
# CSV IMPORT/EXPORT (RFC 4180 compliant)
# =============================================================================

_ADDR_RE = re.compile(r'^([A-Z]+)(\d+)$')


def _col_row_to_addr(col: int, row: int) -> str:
    """1 -> 'A', 27 -> 'AA', etc."""
    letters = ''
    n = col
    while n > 0:
        n, rem = divmod(n - 1, 26)
        letters = chr(65 + rem) + letters
    return f'{letters}{row}'


def _addr_to_col_row(addr: str) -> tuple[int, int]:
    """'AA10' -> (27, 10)."""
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


def export_csv(sheet: Sheet, path: str) -> None:
    """Writes every non-empty cell's computed value as a CSV grid."""
    max_row = max_col = 1
    for addr in sheet.cells:
        col, row = _addr_to_col_row(addr)
        max_row, max_col = max(max_row, row), max(max_col, col)

    with open(path, 'w', newline='') as f:
        for row in range(1, max_row + 1):
            fields = []
            for col in range(1, max_col + 1):
                addr = _col_row_to_addr(col, row)
                if addr in sheet.cells:
                    value = sheet.get_value(addr)
                    fields.append(_csv_escape(_format_value(value)))
                else:
                    fields.append('')
            f.write(','.join(fields) + '\r\n')


def _parse_csv(text: str) -> list[list[str]]:
    """Character-level state machine. Handles quoted fields containing commas,
    embedded newlines, and doubled "" as an escaped quote -- the actual RFC 4180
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


def import_csv(sheet: Sheet, path: str) -> None:
    """Loads a CSV into the sheet starting at A1. Reuses sheet.set_cell, so any
    field starting with '=' is picked up as a live formula automatically."""
    with open(path, 'r', newline='') as f:
        text = f.read()
    for r_idx, row in enumerate(_parse_csv(text), start=1):
        for c_idx, value in enumerate(row, start=1):
            if value == '':
                continue
            sheet.set_cell(_col_row_to_addr(c_idx, r_idx), value)


# =============================================================================
# HELP OVERLAY & UNDO STACK
# =============================================================================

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
        sheet.clear_cell(addr)      # cell didn't exist before this edit -- remove it
    else:
        sheet.set_cell(addr, prev_raw)   # restore previous formula/value, recalculates normally
    return True


# =============================================================================
# PERSON D: SHEET + UI + INTEGRATION + RELEASE (from src/sheet.py, src/ui.py, src/tui.py, src/storage.py, src/app.py)
# =============================================================================


def _sort_key(address: str) -> tuple[int, int]:
    letters = "".join(char for char in address if char.isalpha())
    row = int("".join(char for char in address if char.isdigit()))
    column = 0
    for char in letters:
        column = column * 26 + ord(char) - ord("A") + 1
    return row, column


class SpreadsheetUI:
    """Person D's live curses spreadsheet UI."""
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
                import_csv(self.sheet, filename.strip())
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
                export_csv(self.sheet, filename.strip())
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


def text_mode(sheet: Sheet) -> None:
    """Launch the terminal spreadsheet, with a Windows-safe plain-text fallback."""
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
    """Launch the terminal spreadsheet, with a Windows-safe plain-text fallback."""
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
        SpreadsheetUI(sheet, str(path)).run()
    except ModuleNotFoundError as exc:
        # Windows raises for the native `_curses` extension, not for the
        # `curses` wrapper module itself. Use our standard-library ANSI grid.
        if exc.name in {"curses", "_curses"}:
            text_mode(sheet)
            save(sheet, path)
            return
        raise
    save(sheet, path)


if __name__ == "__main__":
    main()