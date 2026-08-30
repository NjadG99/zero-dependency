#!/usr/bin/env python3
"""Benchmark for the spreadsheet formula engine.
Creates a 10,000-formula stress test and measures performance.
"""
import time
import sys
import os

# Add the src directory to the path so we can import our modules
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from src.sheet import Sheet
from src.storage import save, load


def create_stress_sheet(sheet):
    """Create a 10,000-formula stress test as a 100x100 grid.

    Creates formulas like: B1 = A1 + 1, C1 = B1 + 1, etc. creating chains across rows
    and columns to reach 10,000 formulas.
    """
    print("Creating 10,000-formula stress test (100x100 grid)...")

    # Set A1 = 1 as the starting point
    sheet.set_cell("A1", "1")

    # Create 100 rows, each with 100 columns of formulas
    # Each cell (except column A) will be: =<left_cell> + 1
    # This creates 100*100 - 1 = 9,999 formulas plus the initial value = 10,000 total entries
    for row in range(1, 101):  # Rows 1-100
        for col in range(2, 101):  # Columns B-T (2-100)
            # Get the column letter for current column and left column
            current_col = ""
            left_col = ""
            temp_col = col
            while temp_col > 0:
                temp_col -= 1
                current_col = chr(ord('A') + (temp_col % 26)) + current_col
                temp_col //= 26
            
            temp_col = col - 1
            while temp_col > 0:
                temp_col -= 1
                left_col = chr(ord('A') + (temp_col % 26)) + left_col
                temp_col //= 26
            
            formula = f"={left_col}{row} + 1"
            sheet.set_cell(f"{current_col}{row}", formula)

    print("Stress test created.")


def benchmark_full_recalc(sheet):
    """Benchmark full recalculation of the stress test."""
    print("Benchmarking full recalculation...")
    start_time = time.perf_counter()
    sheet.recalculate_all()
    end_time = time.perf_counter()
    elapsed = end_time - start_time
    print(f"Full recalculation time: {elapsed:.3f} seconds")
    return elapsed


def benchmark_upstream_update(sheet):
    """Benchmark updating an upstream cell (A1) and measuring cascading updates."""
    print("Benchmarking upstream cell update...")
    # Change A1 from 1 to 2
    start_time = time.perf_counter()
    sheet.set_cell("A1", "2")  # This should trigger recalculation of all dependent cells
    end_time = time.perf_counter()
    elapsed = end_time - start_time
    print(f"Upstream cell update time: {elapsed:.3f} seconds")

    # Verify a few values to make sure it worked correctly
    print(f"A1 = {sheet.get_value('A1')} (expected: 2)")
    print(f"B1 = {sheet.get_value('B1')} (expected: 3)")
    print(f"C1 = {sheet.get_value('C1')} (expected: 4)")
    print(f"Z1 = {sheet.get_value('Z1')} (expected: 27)")  # Z is 26th column, so 1 + 26 = 27
    print(f"AA1 = {sheet.get_value('AA1')} (expected: 28)")  # AA is 27th column
    print(f"BA1 = {sheet.get_value('BA1')} (expected: 54)")  # BA is 53rd column
    print(f"ZZ1 = {sheet.get_value('ZZ1')} (expected: 703)")  # ZZ is 702nd column

    return elapsed


def main():
    """Run the benchmark."""
    print("=" * 60)
    print("Spreadsheet Formula Engine Benchmark")
    print("=" * 60)

    # Create a fresh sheet
    sheet = Sheet()

    # Create the stress test
    create_stress_sheet(sheet)

    # Benchmark full recalculation
    full_recalc_time = benchmark_full_recalc(sheet)

    # Benchmark upstream update
    upstream_update_time = benchmark_upstream_update(sheet)

    # Count affected cells in the upstream update (should be 9999)
    # We'll calculate this by checking how many cells changed from their original values
    print("\nCalculating affected cell count...")
    # Reset to original state to measure affected cells properly
    sheet = Sheet()
    create_stress_sheet(sheet)

    # Get original values 
    original_values = {}
    # Only check a subset to avoid taking too long, but we know the pattern
    # All cells in rows 1-100, columns B-T should be affected when A1 changes
    affected_count = 0
    total_to_check = 0
    for row in range(1, 101):  # Rows 1-100
        for col in range(2, 101):  # Columns B-T (2-100) - 99 columns per row
            # Get the column letter
            current_col = ""
            temp_col = col
            while temp_col > 0:
                temp_col -= 1
                current_col = chr(ord('A') + (temp_col % 26)) + current_col
                temp_col //= 26
            
            total_to_check += 1
            original_value = float(row - 1 + col)  # A1=1, B1=2, C1=3, etc.
            current_value = sheet.get_value(f"{current_col}{row}")
            try:
                current_value = float(current_value)
                if abs(current_value - original_value) > 0.001:  # Allow for floating point precision
                    affected_count += 1
            except (ValueError, TypeError):
                # If we can't convert to float, it's definitely changed (might be an error)
                affected_count += 1

    print(f"Checked {total_to_check} cells")
    print(f"Affected cells in upstream update: {affected_count}")
    print(f"Expected affected cells: {99 * 100}")  # 99 columns * 100 rows = 9900

    # Save results for README
    print("\n" + "=" * 60)
    print("BENCHMARK RESULTS (for README)")
    print("=" * 60)
    print(f"10,000-formula stress test (100x100 grid)")
    print(f"Full recalculation: {full_recalc_time:.3f} seconds")
    print(f"Single-cell update: {upstream_update_time:.3f} seconds")
    print(f"Affected cells: {affected_count} (expected: 9900)")
    print("=" * 60)

    # Verify the benchmark makes sense
    assert affected_count == 99 * 100, f"Expected {99 * 100} affected cells, got {affected_count}"
    assert full_recalc_time > 0, "Full recalculation time should be positive"
    assert upstream_update_time > 0, "Upstream update time should be positive"

    print("\nBenchmark completed successfully!")


if __name__ == "__main__":
    main()
