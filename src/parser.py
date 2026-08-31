"""Person A: hand-written formula parser.

This module deliberately stops at the abstract syntax tree and direct formula
dependencies. Evaluation, recalculation, persistence, and terminal UI belong
to the other project components.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Iterable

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
        elif char.isalpha():
            match = re.match(r"[A-Za-z]+[0-9]*", source[i:]); assert match
            word = match.group().upper()
            tokens.append(Token("CELL" if any(c.isdigit() for c in word) else "NAME", word, position)); i += len(word)
        elif char == '"':
            match = re.match(r'"(?:[^"\\]|\\.)*"', source[i:])
            if not match: raise FormulaError("unterminated string literal", position)
            string_text = match.group()
            # Remove surrounding quotes and handle escape sequences
            value = string_text[1:-1].replace('\\"', '"').replace('\\\\', '\\')
            tokens.append(Token("STRING", value, position))
            i += len(string_text)
        else: raise FormulaError(f"unexpected character '{char}'", position)
    tokens.append(Token("EOF", "", len(source) + offset)); return tokens

@dataclass(frozen=True)
class Number: value: float
@dataclass(frozen=True)
class Cell: address: str
@dataclass(frozen=True)
class Range: start: str; end: str
@dataclass(frozen=True)
class String: value: str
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