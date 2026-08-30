#!/usr/bin/env python3
"""Fuzz test for the formula parser.

Generates 10,000 randomized inputs, ensuring each produces either a valid AST
or clean ParseError with 0 unexpected crashes.
"""
import random
import string
import sys
import traceback
from src.parser import parse_formula, FormulaError

def random_formula(length: int) -> str:
    """Generate a random formula-like string of given length."""
    if length == 0:
        return ""

    # Characters that can appear in formulas
    chars = (
        "0123456789.+-*/^(),:=<>!@#$%^&*|~`\\\"'?;: "
        + string.ascii_letters
    )

    # Start with '=' about 50% of the time to make valid formulas more likely
    if random.random() < 0.5 and length > 0:
        return "=" + "".join(random.choice(chars) for _ in range(length - 1))
    else:
        return "".join(random.choice(chars) for _ in range(length))

def test_random_input(formula: str) -> bool:
    """Test a single random input. Returns True if no unexpected crash."""
    try:
        result = parse_formula(formula)
        # If we get here, parsing succeeded - this is good
        return True
    except FormulaError as e:
        # FormulaError is expected for malformed formulas - this is good
        # Check that the error has a position attribute
        if not hasattr(e, 'position'):
            print(f"ERROR: FormulaError missing position attribute: {e}")
            print(f"  Formula: {repr(formula)}")
            return False
        return True
    except Exception as e:
        # Any other exception is unexpected - this is bad
        print(f"UNEXPECTED CRASH: {type(e).__name__}: {e}")
        print(f"  Formula: {repr(formula)}")
        traceback.print_exc()
        return False

def main():
    """Run the fuzz test."""
    print("Starting fuzz test for formula parser...")
    print("Generating 10,000 random inputs...")

    random.seed(42)  # For reproducible results

    crashes = 0
    total_tests = 10000

    # Test various lengths of formulas
    for i in range(total_tests):
        # Vary the length from 0 to 20 characters mostly, with occasional longer ones
        if random.random() < 0.1:  # 10% chance of longer formula
            length = random.randint(0, 100)
        else:
            length = random.randint(0, 20)

        formula = random_formula(length)

        if not test_random_input(formula):
            crashes += 1

        # Progress indicator
        if (i + 1) % 1000 == 0:
            print(f"  Completed {i + 1}/{total_tests} tests...")

    print(f"\nFuzz test completed.")
    print(f"Total tests: {total_tests}")
    print(f"Unexpected crashes: {crashes}")

    if crashes == 0:
        print("SUCCESS: No unexpected crashes detected!")
        return 0
    else:
        print(f"FAILURE: {crashes} unexpected crashes detected.")
        return 1

if __name__ == "__main__":
    sys.exit(main())