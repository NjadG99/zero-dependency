"""Unit tests for the formula parser."""
import unittest
from src.parser import (
    parse_formula, FormulaError, Token,
    Number, Cell, Range, Unary, Binary, Call
)

class TestParser(unittest.TestCase):

    # Tokenizer tests
    def test_tokenize_numbers(self):
        tokens = parse_formula("=123")
        self.assertIsInstance(tokens, Number)
        self.assertEqual(tokens.value, 123.0)

        tokens = parse_formula("=123.45")
        self.assertIsInstance(tokens, Number)
        self.assertEqual(tokens.value, 123.45)

        tokens = parse_formula("=.5")
        self.assertIsInstance(tokens, Number)
        self.assertEqual(tokens.value, 0.5)

    def test_tokenize_cell_references(self):
        ast = parse_formula("=A1")
        self.assertIsInstance(ast, Cell)
        self.assertEqual(ast.address, "A1")

        ast = parse_formula("=ZZ999")
        self.assertIsInstance(ast, Cell)
        self.assertEqual(ast.address, "ZZ999")

    def test_tokenize_ranges(self):
        ast = parse_formula("=A1:B2")
        self.assertIsInstance(ast, Range)
        self.assertEqual(ast.start, "A1")
        self.assertEqual(ast.end, "B2")

    def test_tokenize_operators(self):
        # Addition
        ast = parse_formula("=1+2")
        self.assertIsInstance(ast, Binary)
        self.assertEqual(ast.operator, "+")
        self.assertIsInstance(ast.left, Number)
        self.assertEqual(ast.left.value, 1.0)
        self.assertIsInstance(ast.right, Number)
        self.assertEqual(ast.right.value, 2.0)

        # Subtraction
        ast = parse_formula("=5-3")
        self.assertIsInstance(ast, Binary)
        self.assertEqual(ast.operator, "-")

        # Multiplication
        ast = parse_formula("=4*5")
        self.assertIsInstance(ast, Binary)
        self.assertEqual(ast.operator, "*")

        # Division
        ast = parse_formula("=10/2")
        self.assertIsInstance(ast, Binary)
        self.assertEqual(ast.operator, "/")

        # Exponentiation
        ast = parse_formula("=2^3")
        self.assertIsInstance(ast, Binary)
        self.assertEqual(ast.operator, "^")

    def test_tokenize_comparisons(self):
        ast = parse_formula("=A1=B1")
        self.assertIsInstance(ast, Binary)
        self.assertEqual(ast.operator, "=")

        ast = parse_formula("=A1<>B1")
        self.assertIsInstance(ast, Binary)
        self.assertEqual(ast.operator, "<>")

        ast = parse_formula("=A1<B1")
        self.assertIsInstance(ast, Binary)
        self.assertEqual(ast.operator, "<")

        ast = parse_formula("=A1>B1")
        self.assertIsInstance(ast, Binary)
        self.assertEqual(ast.operator, ">")

        ast = parse_formula("=A1<=B1")
        self.assertIsInstance(ast, Binary)
        self.assertEqual(ast.operator, "<=")

        ast = parse_formula("=A1>=B1")
        self.assertIsInstance(ast, Binary)
        self.assertEqual(ast.operator, ">=")

    def test_tokenize_parentheses(self):
        ast = parse_formula("=(1+2)*3")
        self.assertIsInstance(ast, Binary)
        self.assertEqual(ast.operator, "*")
        self.assertIsInstance(ast.left, Binary)
        self.assertEqual(ast.left.operator, "+")
        self.assertIsInstance(ast.right, Number)
        self.assertEqual(ast.right.value, 3.0)

    def test_function_calls(self):
        # Single argument
        ast = parse_formula("=SUM(A1)")
        self.assertIsInstance(ast, Call)
        self.assertEqual(ast.name, "SUM")
        self.assertEqual(len(ast.arguments), 1)
        self.assertIsInstance(ast.arguments[0], Cell)
        self.assertEqual(ast.arguments[0].address, "A1")

        # Multiple arguments
        ast = parse_formula("=SUM(A1, B2, C3)")
        self.assertIsInstance(ast, Call)
        self.assertEqual(ast.name, "SUM")
        self.assertEqual(len(ast.arguments), 3)
        self.assertEqual(ast.arguments[0].address, "A1")
        self.assertEqual(ast.arguments[1].address, "B2")
        self.assertEqual(ast.arguments[2].address, "C3")

        # Known functions
        for func in ["AVERAGE", "MIN", "MAX", "COUNT", "IF"]:
            ast = parse_formula(f"={func}(A1)")
            self.assertIsInstance(ast, Call)
            self.assertEqual(ast.name, func)

    def test_precedence_levels(self):
        # Power has higher precedence than unary
        # -2^2 = -(2^2) = -4, not (-2)^2 = 4
        ast = parse_formula("=-2^2")
        self.assertIsInstance(ast, Unary)
        self.assertEqual(ast.operator, "-")
        self.assertIsInstance(ast.operand, Binary)
        self.assertEqual(ast.operand.operator, "^")
        self.assertEqual(ast.operand.left.value, 2.0)
        self.assertEqual(ast.operand.right.value, 2.0)

        # Power is right-associative
        ast = parse_formula("=2^3^2")
        # Should be 2^(3^2) = 2^9 = 512, not (2^3)^2 = 8^2 = 64
        self.assertIsInstance(ast, Binary)
        self.assertEqual(ast.operator, "^")
        self.assertIsInstance(ast.left, Number)
        self.assertEqual(ast.left.value, 2.0)
        self.assertIsInstance(ast.right, Binary)
        self.assertEqual(ast.right.operator, "^")
        self.assertEqual(ast.right.left.value, 3.0)
        self.assertEqual(ast.right.right.value, 2.0)

        # Multiplication/division before addition/subtraction
        ast = parse_formula("=1+2*3")
        self.assertIsInstance(ast, Binary)
        self.assertEqual(ast.operator, "+")
        self.assertIsInstance(ast.left, Number)
        self.assertEqual(ast.left.value, 1.0)
        self.assertIsInstance(ast.right, Binary)
        self.assertEqual(ast.right.operator, "*")

        # Addition/subtraction left-associative
        ast = parse_formula("=1-2+3")
        self.assertIsInstance(ast, Binary)
        self.assertEqual(ast.operator, "+")  # Left associative: (1-2)+3
        self.assertIsInstance(ast.left, Binary)
        self.assertEqual(ast.left.operator, "-")
        self.assertIsInstance(ast.right, Number)
        self.assertEqual(ast.right.value, 3.0)

        # Comparisons have lowest precedence
        ast = parse_formula("=1+2*3<7-1")
        self.assertIsInstance(ast, Binary)
        self.assertEqual(ast.operator, "<")
        self.assertIsInstance(ast.left, Binary)
        self.assertEqual(ast.left.operator, "+")
        self.assertIsInstance(ast.left.right, Binary)
        self.assertEqual(ast.left.right.operator, "*")
        self.assertIsInstance(ast.right, Binary)
        self.assertEqual(ast.right.operator, "-")

    def test_unary_plus_minus(self):
        ast = parse_formula("=+5")
        self.assertIsInstance(ast, Unary)
        self.assertEqual(ast.operator, "+")
        self.assertIsInstance(ast.operand, Number)
        self.assertEqual(ast.operand.value, 5.0)

        ast = parse_formula("= -5")  # space allowed
        self.assertIsInstance(ast, Unary)
        self.assertEqual(ast.operator, "-")
        self.assertIsInstance(ast.operand, Number)
        self.assertEqual(ast.operand.value, 5.0)

        # Double unary
        ast = parse_formula("=--5")
        self.assertIsInstance(ast, Unary)
        self.assertEqual(ast.operator, "-")
        self.assertIsInstance(ast.operand, Unary)
        self.assertEqual(ast.operand.operator, "-")
        self.assertIsInstance(ast.operand.operand, Number)
        self.assertEqual(ast.operand.operand.value, 5.0)

    def test_nested_functions(self):
        ast = parse_formula("=SUM(A1, AVERAGE(B2:B3))")
        self.assertIsInstance(ast, Call)
        self.assertEqual(ast.name, "SUM")
        self.assertEqual(len(ast.arguments), 2)
        self.assertIsInstance(ast.arguments[0], Cell)
        self.assertEqual(ast.arguments[0].address, "A1")
        self.assertIsInstance(ast.arguments[1], Call)
        self.assertEqual(ast.arguments[1].name, "AVERAGE")
        self.assertEqual(len(ast.arguments[1].arguments), 1)
        self.assertIsInstance(ast.arguments[1].arguments[0], Range)

    def test_error_handling(self):
        # Missing equals
        with self.assertRaises(FormulaError) as cm:
            parse_formula("1+2")
        self.assertIn("formula must begin with '='", str(cm.exception))
        self.assertEqual(cm.exception.position, 0)

        # Invalid number format (treated as unexpected token during parsing)
        with self.assertRaises(FormulaError) as cm:
            parse_formula("=1.2.3")
        self.assertIn("unexpected token", str(cm.exception))
        self.assertEqual(cm.exception.position, 4)  # Position of '.3'

        # Unexpected character
        with self.assertRaises(FormulaError) as cm:
            parse_formula("=@")
        self.assertIn("unexpected character '@'", str(cm.exception))
        self.assertEqual(cm.exception.position, 1)

        # Missing operand
        with self.assertRaises(FormulaError) as cm:
            parse_formula("=1+")
        self.assertIn("expected a value", str(cm.exception))
        self.assertEqual(cm.exception.position, 3)  # Position after '+'

        # Unclosed parenthesis
        with self.assertRaises(FormulaError) as cm:
            parse_formula("=(1+2")
        self.assertIn("expected ')'", str(cm.exception))
        self.assertEqual(cm.exception.position, 5)

        # Unknown cell reference
        with self.assertRaises(FormulaError) as cm:
            parse_formula("=A0")  # Row 0 invalid
        self.assertIn("invalid cell reference", str(cm.exception))
        self.assertEqual(cm.exception.position, 1)

        # Valid range (reversed ranges are parsed but caught later in dependency expansion)
        ast = parse_formula("=B1:A1")
        self.assertIsInstance(ast, Range)
        self.assertEqual(ast.start, "B1")
        self.assertEqual(ast.end, "A1")

    def test_error_positions(self):
        # Test that error positions are accurate
        with self.assertRaises(FormulaError) as cm:
            parse_formula("=1+@")
        self.assertEqual(cm.exception.position, 3)  # @ is at position 3 in "1+@" (0-based after =)

        with self.assertRaises(FormulaError) as cm:
            parse_formula("=+*")
        self.assertEqual(cm.exception.position, 2)  # * is at position 2 in "+*"

        with self.assertRaises(FormulaError) as cm:
            parse_formula("=SUM(")
        self.assertEqual(cm.exception.position, 5)  # End of "SUM(" is at position 5

    def test_trailing_tokens(self):
        # Test that trailing tokens after valid expression cause error
        with self.assertRaises(FormulaError) as cm:
            parse_formula("=1+2 abc")
        self.assertIn("unexpected token 'ABC'", str(cm.exception))  # Tokenizer uppercases
        self.assertEqual(cm.exception.position, 5)  # Position of 'A' in "ABC"

    # Edge cases and additional tests
    def test_whitespace_handling(self):
        ast = parse_formula("= 1 + 2 * 3 ")
        self.assertIsInstance(ast, Binary)
        self.assertEqual(ast.operator, "+")
        self.assertIsInstance(ast.left, Number)
        self.assertEqual(ast.left.value, 1.0)
        self.assertIsInstance(ast.right, Binary)
        self.assertEqual(ast.right.operator, "*")

    def test_complex_expression(self):
        ast = parse_formula("=SUM(A1:A5)*2+MAX(B1:B10)-3^2")
        self.assertIsInstance(ast, Binary)
        self.assertEqual(ast.operator, "-")
        # Left side: ((SUM * 2) + MAX)
        self.assertIsInstance(ast.left, Binary)
        self.assertEqual(ast.left.operator, "+")
        self.assertIsInstance(ast.left.left, Binary)
        self.assertEqual(ast.left.left.operator, "*")
        self.assertIsInstance(ast.left.left.left, Call)
        self.assertEqual(ast.left.left.left.name, "SUM")
        self.assertIsInstance(ast.left.left.right, Number)
        self.assertEqual(ast.left.left.right.value, 2.0)
        self.assertIsInstance(ast.left.right, Call)
        self.assertEqual(ast.left.right.name, "MAX")
        # Right side: (3^2)
        self.assertIsInstance(ast.right, Binary)
        self.assertEqual(ast.right.operator, "^")
        self.assertIsInstance(ast.right.left, Number)
        self.assertEqual(ast.right.left.value, 3.0)
        self.assertIsInstance(ast.right.right, Number)
        self.assertEqual(ast.right.right.value, 2.0)

if __name__ == "__main__":
    unittest.main()