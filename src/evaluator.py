"""Person B: AST evaluator for spreadsheet formulas."""

from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Iterable, Tuple

from src.functions import (
    ERR_DIV0, ERR_NAME, ERR_REF, ERR_VALUE, ERR_CIRCULAR,
    ERRORS, is_error, is_number, to_number, call_function,
    flatten_values
)


# =============================================================================
# RANGE EXPANSION HELPERS (independent from Person C)
# =============================================================================

def column_to_index(column: str) -> int:
    """Convert column letters to 1-based index. A->1, Z->26, AA->27, etc."""
    column = column.upper()
    result = 0
    for ch in column:
        result = result * 26 + (ord(ch) - ord('A') + 1)
    return result


def index_to_column(index: int) -> str:
    """Convert 1-based index to column letters. 1->A, 26->Z, 27->AA, etc."""
    if index < 1:
        raise ValueError(f"Column index must be >= 1, got {index}")
    result = ""
    while index > 0:
        index -= 1
        result = chr(ord('A') + (index % 26)) + result
        index //= 26
    return result


def parse_cell(cell: str) -> Tuple[int, int]:
    """Parse cell address into (column_index, row_index). Both 1-based."""
    cell = cell.upper()
    import re
    match = re.fullmatch(r"([A-Z]+)([1-9][0-9]*)", cell)
    if not match:
        raise ValueError(f"Invalid cell address: {cell}")
    col_str, row_str = match.groups()
    col_idx = column_to_index(col_str)
    row_idx = int(row_str)
    if row_idx < 1:
        raise ValueError(f"Row must be >= 1, got {row_idx}")
    return col_idx, row_idx


def expand_range(start_cell: str, end_cell: str) -> List[str]:
    """Expand a range like A1:B3 into individual cell addresses.
    Row-major order (matches Person C): A1, B1, A2, B2, A3, B3"""
    start_col, start_row = parse_cell(start_cell)
    end_col, end_row = parse_cell(end_cell)

    min_col = min(start_col, end_col)
    max_col = max(start_col, end_col)
    min_row = min(start_row, end_row)
    max_row = max(start_row, end_row)

    cells = []
    for row in range(min_row, max_row + 1):
        for col in range(min_col, max_col + 1):
            col_letters = index_to_column(col)
            cells.append(f"{col_letters}{row}")
    return cells


# =============================================================================
# MAIN EVALUATOR
# =============================================================================

Resolver = Callable[[str], Any]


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


def _is_string_node(node: Any) -> bool:
    """Check if node is a STRING node (has value attribute that's a string)."""
    return hasattr(node, 'value') and isinstance(getattr(node, 'value', None), str)


def evaluate(node: Any, resolver: Resolver) -> Any:
    """Evaluate an AST node with the given resolver function.

    Args:
        node: AST node (duck-typed for Number, Cell, Range, Unary, Binary, Call)
        resolver: Function(cell_address) -> value or error

    Returns:
        Evaluated value or spreadsheet error string
    """
    # Handle error propagation early
    if is_error(node):
        return node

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
    # String concatenation operator
    if op == "&":
        return str(left) + str(right)

    # Arithmetic operators
    if op in ("+", "-", "*", "/", "^"):
        return apply_arithmetic(op, left, right)

    # Comparison operators
    if op in ("=", "<>", "<", ">", "<=", ">="):
        return apply_comparison(op, left, right)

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


def evaluate_call(node: Call, resolver: Resolver) -> Any:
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


def evaluate_if(node: Call, resolver: Resolver) -> Any:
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


# =============================================================================
# AST NODE CLASSES (for testing without Person A's parser)
# =============================================================================

@dataclass(frozen=True)
class Number:
    value: float


@dataclass(frozen=True)
class String:
    value: str


@dataclass(frozen=True)
class Cell:
    address: str


@dataclass(frozen=True)
class Range:
    start: str
    end: str


@dataclass(frozen=True)
class Unary:
    operator: str
    operand: object


@dataclass(frozen=True)
class Binary:
    operator: str
    left: object
    right: object


@dataclass(frozen=True)
class Call:
    name: str
    arguments: tuple[object, ...]