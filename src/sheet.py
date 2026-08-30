"""Person D's integration layer: grid ownership and incremental recalculation.

This module deliberately contains no formula grammar or built-in function
logic. It connects Person A's parser, Person B's evaluator, and Person C's
dependency graph into the model used by the terminal UI and storage layer.
"""
from __future__ import annotations

import re
from typing import Any, Iterable

from src.depgraph import DependencyGraph, normalize_cell
from src.evaluator import evaluate
from src.functions import ERR_CIRCULAR, ERR_REF
from src.terminal_spreadsheet import FormulaError, normalise_cell, parse_formula


ERR_PARSE = "#PARSE!"
_NUMBER = re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$")


class Sheet:
    """A one-sheet model with input text and separately cached display values."""

    def __init__(self) -> None:
        self.cells: dict[str, str] = {}
        self.values: dict[str, Any] = {}
        self._asts: dict[str, object] = {}
        self.graph = DependencyGraph()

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
            affected.update(self.graph.recalc_order(cell))
        self._calculate(affected)
        return {cell: self.get_value(cell) for cell in affected}

    def recalculate_all(self) -> dict[str, Any]:
        """Evaluate formulas after a bulk load in dependency-first order."""
        self._calculate(set(self.cells))
        return dict(self.values)

    def _calculate(self, affected: set[str]) -> None:
        cyclic = {cell for cell in self._asts if self.graph.has_cycle(cell)}
        # Person C's graph also includes literal references. Filter those out,
        # keep independent formulas, then preserve dependency-first ordering.
        ordered = self.graph.full_topological_order()
        formulas = [cell for cell in ordered if cell in self._asts and cell in affected]
        formulas += sorted((affected & set(self._asts)) - set(formulas))
        for cell in formulas:
            if cell in cyclic:
                self.values[cell] = ERR_CIRCULAR
            else:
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
