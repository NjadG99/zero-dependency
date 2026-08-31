"""Person D's integration layer: grid ownership and incremental recalculation.

This module deliberately contains no formula grammar or built-in function
logic. It connects Person A's parser, Person B's evaluator, and Person C's
dependency graph into the model used by the terminal UI and storage layer.
"""
from __future__ import annotations

import re
import time
from typing import Any, Iterable

from src.depgraph import DependencyGraph, normalize_cell
from src.evaluator import evaluate
from src.functions import ERR_CIRCULAR, ERR_REF
from src.parser import FormulaError, normalise_cell, parse_formula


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
            # Remove old dependencies
            self.graph.set_formula(address, "")
            if source.startswith("="):
                try:
                    ast = parse_formula(source)
                    self._asts[address] = ast
                    # Set new dependencies
                    self.graph.set_formula(address, source)
                    self.values.pop(address, None)
                except FormulaError as exc:
                    self._asts.pop(address, None)
                    self.values[address] = f"{ERR_PARSE} {exc}"
            else:
                self._asts.pop(address, None)
                # For literals, graph already cleared above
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

    def recalculate(self, changed_cells: Iterable[str] | None = None) -> dict[str, Any]:
        """Recompute changed cells and their transitive dependents only.
        If changed_cells is None, recalculate the whole sheet."""
        start = time.perf_counter()
        if changed_cells is None:
            return self.recalculate_all()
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
        self._calculate(affected)
        result = {cell: self.get_value(cell) for cell in affected}
        end = time.perf_counter()
        self.last_recalculated = len(result)
        self.last_recalc_time = (end - start) * 1000  # milliseconds
        return result

    def recalculate_all(self) -> dict[str, Any]:
        """Evaluate formulas after a bulk load in dependency-first order."""
        start = time.perf_counter()
        self._calculate(set(self.cells))
        result = dict(self.values)
        end = time.perf_counter()
        self.last_recalculated = len(result)
        self.last_recalc_time = (end - start) * 1000  # milliseconds
        return result

    def _calculate(self, affected: set[str]) -> None:
        # Only check cycles on affected formula cells (incremental)
        # Single topological sort with cycle detection instead of N separate has_cycle calls
        affected_formulas = affected & set(self._asts)
        ordered, cyclic = self.graph.topological_sort_with_cycles(affected_formulas)
        # Evaluate non-cyclic cells in dependency order
        for cell in ordered:
            self.values[cell] = evaluate(self._asts[cell], self._resolve_cell)
        # Mark cyclic cells as circular reference errors
        for cell in cyclic:
            self.values[cell] = ERR_CIRCULAR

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

    def save(self, path: str | Path) -> None:
        from src.storage import save
        save(self, path)

    def load(self, path: str | Path) -> int:
        from src.storage import load
        return load(self, path)

    # --- additive, not part of the frozen contract, safe to add ---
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
