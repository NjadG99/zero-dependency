"""Person B: built-in spreadsheet functions."""

from __future__ import annotations
from typing import Iterable, List, Any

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
    # If any argument is an error, propagate the error
    for arg in args:
        if is_error(arg):
            return arg
    # Convert all arguments to strings and concatenate
    return "".join(str(arg) for arg in args)


def func_len(args: List[Any]) -> Any:
    """LEN returns the length of a string."""
    if len(args) != 1:
        return ERR_VALUE
    arg = args[0]
    if is_error(arg):
        return arg
    return len(str(arg))


def func_upper(args: List[Any]) -> Any:
    """UPPER converts a string to uppercase."""
    if len(args) != 1:
        return ERR_VALUE
    arg = args[0]
    if is_error(arg):
        return arg
    return str(arg).upper()


def func_lower(args: List[Any]) -> Any:
    """LOWER converts a string to lowercase."""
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


def call_function(name: str, args: List[Any]) -> Any:
    """Dispatch function call by name. Returns #NAME? for unknown functions."""
    name_upper = name.upper()
    if name_upper not in FUNCTIONS:
        return ERR_NAME
    return FUNCTIONS[name_upper](args)