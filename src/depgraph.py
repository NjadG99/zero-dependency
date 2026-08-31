"""
Spreadsheet Dependency Graph — Person C Implementation

Core responsibilities:
- extract_refs(formula): Extract cell references from raw formula strings, expand ranges
- DependencyGraph: Maintains forward (deps) and reverse (dependents) graphs
- set_formula(cell, formula): Update both graph directions, handle formula replacement
- get_dependents(cell): Return immediate dependents
- has_cycle(start_cell): DFS cycle detection with recursion path tracking
- recalc_order(changed_cell): Collect affected nodes + topological sort (Kahn's)
- full_topological_order(): Full graph topological sort for initial load
"""

import time
from typing import List, Set, Dict, Tuple
from collections import deque

# Import AST-based reference extraction from parser
from src.parser import parse_formula, referenced_cells, FormulaError


# =============================================================================
# CELL ADDRESS HELPERS
# =============================================================================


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


# =============================================================================
# REFERENCE EXTRACTION
# =============================================================================

def extract_refs(formula: str) -> List[str]:
    """
    Extract all cell references from a formula string using AST-based parsing.
    Expands ranges into individual cell addresses.
    Returns deduplicated list (deterministic order via sorting).
    """
    if not formula or not formula.startswith('='):
        return []

    try:
        # Parse formula into AST, then extract references
        ast = parse_formula(formula)
        refs = referenced_cells(ast)
        return sorted(refs)
    except FormulaError:
        # If parsing fails, fall back to empty list (invalid formula)
        return []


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

        # Extract new references
        new_deps = set(extract_refs(formula))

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
        Detect cycle reachable from start_cell using iterative DFS.
        Traverses forward dependency edges (deps).
        Returns True if a cycle is found, False otherwise.
        """
        start_cell = self._normalize(start_cell)

        visited: Set[str] = set()  # Nodes completely processed
        rec_stack: Set[str] = set()  # Nodes in the current DFS path
        # Stack for DFS: each element is (node, neighbor_list, index)
        # We'll store the node and an iterator over its dependencies, but we need to be able to resume.
        # Instead, we store the node and the list of dependencies, and an index.
        stack: List[Tuple[str, List[str], int]] = []

        # Initialize
        visited.add(start_cell)
        rec_stack.add(start_cell)
        neighbors = list(self.deps.get(start_cell, set()))
        stack.append((start_cell, neighbors, 0))

        while stack:
            node, neighbors, index = stack[-1]
            if index < len(neighbors):
                neighbor = neighbors[index]
                # Increment the index for the current node
                stack[-1] = (node, neighbors, index + 1)
                if neighbor in rec_stack:
                    return True  # Cycle detected
                if neighbor not in visited:
                    visited.add(neighbor)
                    rec_stack.add(neighbor)
                    neighbor_neighbors = list(self.deps.get(neighbor, set()))
                    stack.append((neighbor, neighbor_neighbors, 0))
                # If neighbor is visited and not in rec_stack, we just continue
            else:
                # Done with this node
                rec_stack.remove(node)
                stack.pop()

        return False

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
        If a cycle is detected, falls back to returning remaining nodes in sorted order.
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
                        inserted = False
                        for i, existing in enumerate(zero_queue):
                            if dep < existing:
                                zero_queue.insert(i, dep)
                                inserted = True
                                break
                        if not inserted:
                            zero_queue.append(dep)

        # If not all nodes processed, there's a cycle in the subgraph
        # Fall back to some order for remaining nodes
        if len(result) != len(nodes):
            remaining = nodes - set(result)
            result.extend(sorted(remaining))

        return result

    def _topological_sort_with_cycles(self, nodes: Set[str]) -> Tuple[List[str], Set[str]]:
        """
        Kahn's algorithm for topological sorting of a subgraph with cycle detection.
        Returns (order, cyclic_nodes) where cyclic_nodes are nodes that couldn't be
        topologically sorted (part of cycles in the subgraph).
        """
        if not nodes:
            return [], set()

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
                        inserted = False
                        for i, existing in enumerate(zero_queue):
                            if dep < existing:
                                zero_queue.insert(i, dep)
                                inserted = True
                                break
                        if not inserted:
                            zero_queue.append(dep)

        # Nodes not in result are part of cycles
        cyclic_nodes = nodes - set(result)

        return result, cyclic_nodes

    def topological_sort_with_cycles(self, nodes: Set[str]) -> Tuple[List[str], Set[str]]:
        """
        Public method to get topological order and cyclic nodes for a subgraph.
        """
        return self._topological_sort_with_cycles(nodes)

    def full_topological_order(self) -> List[str]:
        """
        Return all nodes in the graph in topological order.
        Used when loading a saved spreadsheet to determine evaluation order.
        Includes all nodes that appear in either deps or dependents.
        Cyclic nodes are appended at the end in sorted order.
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

    def _recalc_order_timed(self, changed_cell: str) -> Tuple[List[str], float]:
        """
        Return cells that need recalculation after changed_cell is modified,
        in dependency-first order (dependencies before dependents), and the elapsed time.
        Does not include changed_cell itself.
        Cyclic nodes are appended at the end in sorted order.
        """
        affected = self._collect_affected(changed_cell)
        start = time.perf_counter()
        order = self._topological_sort(affected)
        end = time.perf_counter()
        return order, end - start

    def recalc_order(self, changed_cell: str) -> List[str]:
        """
        Return cells that need recalculation after changed_cell is modified,
        in dependency-first order (dependencies before dependents).
        Does not include changed_cell itself.
        Cyclic nodes are appended at the end in sorted order.
        """
        order, _ = self._recalc_order_timed(changed_cell)
        return order

    def get_recalc_order_metrics(self, changed_cell: str) -> Tuple[int, float]:
        """
        Return (number of affected cells, elapsed time in seconds) for the transitive dependents
        of changed_cell (excluding changed_cell itself).
        """
        affected = self._collect_affected(changed_cell)
        start = time.perf_counter()
        order = self._topological_sort(affected)
        end = time.perf_counter()
        return len(order), end - start

    def topological_sort(self, nodes: Set[str]) -> List[str]:
        """
        Return the given nodes in topological order (dependencies before dependents).
        Only considers dependency edges between nodes in the given set.
        Used for incremental recalculation on a subgraph.
        Cyclic nodes are appended at the end in sorted order.
        """
        return self._topological_sort(nodes)

    def topological_sort_with_cycles(self, nodes: Set[str]) -> Tuple[List[str], Set[str]]:
        """
        Return the given nodes in topological order, plus the set of nodes involved in cycles.
        Used for incremental recalculation with cycle detection.
        """
        if not nodes:
            return [], set()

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
                        inserted = False
                        for i, existing in enumerate(zero_queue):
                            if dep < existing:
                                zero_queue.insert(i, dep)
                                inserted = True
                                break
                        if not inserted:
                            zero_queue.append(dep)

        # Nodes not in result are part of cycles
        cyclic = nodes - set(result)
        # For deterministic output, sort cyclic nodes
        cyclic_sorted = sorted(cyclic)
        # Append cyclic nodes at the end
        result.extend(cyclic_sorted)

        return result, cyclic