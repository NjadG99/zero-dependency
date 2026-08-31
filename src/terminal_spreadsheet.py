"""Compatibility wrapper: re-exports the canonical parser from src.parser.

This module exists only for backwards compatibility. New code should import
directly from src.parser.
"""
from src.parser import (
    FormulaError,
    normalise_cell,
    parse_formula,
    tokenize,
    Token,
    Number,
    Cell,
    Range,
    String,
    Unary,
    Binary,
    Call,
    Parser,
    referenced_cells,
    expand_range,
    index_to_column,
    MAX_COLUMN,
    MAX_ROW,
)

__all__ = [
    "FormulaError",
    "normalise_cell",
    "parse_formula",
    "tokenize",
    "Token",
    "Number",
    "Cell",
    "Range",
    "String",
    "Unary",
    "Binary",
    "Call",
    "Parser",
    "referenced_cells",
    "expand_range",
    "index_to_column",
    "MAX_COLUMN",
    "MAX_ROW",
]