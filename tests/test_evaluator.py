import unittest
from src.evaluator import (
    evaluate, column_to_index, index_to_column, parse_cell, expand_range,
    Number, Cell, Range, Unary, Binary, Call
)
from src.functions import (
    ERR_DIV0, ERR_NAME, ERR_REF, ERR_VALUE, ERR_CIRCULAR,
    is_error, is_number, to_number
)


class TestEvaluatorHelpers(unittest.TestCase):
    """Test the helper functions for range expansion."""

    def test_column_to_index(self):
        self.assertEqual(column_to_index("A"), 1)
        self.assertEqual(column_to_index("Z"), 26)
        self.assertEqual(column_to_index("AA"), 27)
        self.assertEqual(column_to_index("AB"), 28)
        self.assertEqual(column_to_index("AZ"), 52)
        self.assertEqual(column_to_index("BA"), 53)
        self.assertEqual(column_to_index("ZZ"), 702)
        self.assertEqual(column_to_index("AAA"), 703)

    def test_index_to_column(self):
        self.assertEqual(index_to_column(1), "A")
        self.assertEqual(index_to_column(26), "Z")
        self.assertEqual(index_to_column(27), "AA")
        self.assertEqual(index_to_column(28), "AB")
        self.assertEqual(index_to_column(52), "AZ")
        self.assertEqual(index_to_column(53), "BA")
        self.assertEqual(index_to_column(702), "ZZ")
        self.assertEqual(index_to_column(703), "AAA")

    def test_parse_cell(self):
        self.assertEqual(parse_cell("A1"), (1, 1))
        self.assertEqual(parse_cell("B2"), (2, 2))
        self.assertEqual(parse_cell("AA10"), (27, 10))
        self.assertEqual(parse_cell("ZZ100"), (702, 100))

        with self.assertRaises(ValueError):
            parse_cell("A0")
        with self.assertRaises(ValueError):
            parse_cell("0A")
        with self.assertRaises(ValueError):
            parse_cell("A")

    def test_expand_range(self):
        # Test single cell
        self.assertEqual(expand_range("A1", "A1"), ["A1"])
        # Test row range
        self.assertEqual(expand_range("A1", "C1"), ["A1", "B1", "C1"])
        # Test column range
        self.assertEqual(expand_range("A1", "A3"), ["A1", "A2", "A3"])
        # Test block range
        self.assertEqual(expand_range("A1", "B2"), ["A1", "B1", "A2", "B2"])
        # Test with reversed order
        self.assertEqual(expand_range("B2", "A1"), ["A1", "B1", "A2", "B2"])
        # Test multi-letter columns
        self.assertEqual(expand_range("A1", "B2"), ["A1", "B1", "A2", "B2"])
        self.assertEqual(expand_range("AA1", "AB2"), ["AA1", "AB1", "AA2", "AB2"])


class TestEvaluator(unittest.TestCase):
    """Test the main evaluator function."""

    def setUp(self):
        # A simple resolver that returns fixed values for known cells
        self.resolver = lambda addr: {
            "A1": 10,
            "A2": 20,
            "B1": 5,
            "B2": "hello",
            "C1": True,
            "C2": False,
            "D1": 0,
        }.get(addr, 0)  # default to 0 for unknown cells

    def test_number_node(self):
        node = Number(42)
        self.assertEqual(evaluate(node, self.resolver), 42)

    def test_cell_node(self):
        node = Cell("A1")
        self.assertEqual(evaluate(node, self.resolver), 10)
        node = Cell("B2")
        self.assertEqual(evaluate(node, self.resolver), "hello")
        node = Cell("Z999")  # unknown cell
        self.assertEqual(evaluate(node, self.resolver), 0)  # resolver returns 0 for unknown

    def test_cell_node_error(self):
        # Test that if resolver raises KeyError, we return ERR_REF
        resolver_that_raises = lambda addr: (_ for _ in ()).throw(KeyError(addr))
        node = Cell("A1")
        self.assertEqual(evaluate(node, resolver_that_raises), ERR_REF)

    def test_range_node(self):
        node = Range("A1", "B2")
        # Expected: [A1, B1, A2, B2] -> [10, 5, 20, "hello"]
        result = evaluate(node, self.resolver)
        self.assertEqual(result, [10, 5, 20, "hello"])

    def test_range_node_with_errors(self):
        resolver_that_raises = lambda addr: (_ for _ in ()).throw(KeyError(addr))
        node = Range("A1", "B2")
        result = evaluate(node, resolver_that_raises)
        self.assertEqual(result, [ERR_REF, ERR_REF, ERR_REF, ERR_REF])

    def test_unary_plus(self):
        node = Unary("+", Number(5))
        self.assertEqual(evaluate(node, self.resolver), 5)
        node = Unary("+", Number(-3))
        self.assertEqual(evaluate(node, self.resolver), -3)

    def test_unary_minus(self):
        node = Unary("-", Number(5))
        self.assertEqual(evaluate(node, self.resolver), -5)
        node = Unary("-", Number(-3))
        self.assertEqual(evaluate(node, self.resolver), 3)

    def test_unary_non_number(self):
        node = Unary("-", Cell("B2"))  # B2 is "hello"
        self.assertEqual(evaluate(node, self.resolver), ERR_VALUE)

    def test_binary_addition(self):
        node = Binary("+", Number(10), Number(5))
        self.assertEqual(evaluate(node, self.resolver), 15)
        node = Binary("+", Number(10), Cell("A1"))  # 10 + 10
        self.assertEqual(evaluate(node, self.resolver), 20)

    def test_binary_subtraction(self):
        node = Binary("-", Number(10), Number(5))
        self.assertEqual(evaluate(node, self.resolver), 5)

    def test_binary_multiplication(self):
        node = Binary("*", Number(10), Number(5))
        self.assertEqual(evaluate(node, self.resolver), 50)

    def test_binary_division(self):
        node = Binary("/", Number(10), Number(5))
        self.assertEqual(evaluate(node, self.resolver), 2)
        node = Binary("/", Number(10), Number(0))
        self.assertEqual(evaluate(node, self.resolver), ERR_DIV0)

    def test_binary_power(self):
        node = Binary("^", Number(2), Number(3))
        self.assertEqual(evaluate(node, self.resolver), 8)

    def test_binary_equality(self):
        node = Binary("=", Number(10), Number(10))
        self.assertEqual(evaluate(node, self.resolver), True)
        node = Binary("=", Number(10), Number(5))
        self.assertEqual(evaluate(node, self.resolver), False)

    def test_binary_inequality(self):
        node = Binary("<>", Number(10), Number(10))
        self.assertEqual(evaluate(node, self.resolver), False)
        node = Binary("<>", Number(10), Number(5))
        self.assertEqual(evaluate(node, self.resolver), True)

    def test_binary_less_than(self):
        node = Binary("<", Number(5), Number(10))
        self.assertEqual(evaluate(node, self.resolver), True)
        node = Binary("<", Number(10), Number(10))
        self.assertEqual(evaluate(node, self.resolver), False)

    def test_binary_greater_than(self):
        node = Binary(">", Number(10), Number(5))
        self.assertEqual(evaluate(node, self.resolver), True)
        node = Binary(">", Number(10), Number(10))
        self.assertEqual(evaluate(node, self.resolver), False)

    def test_binary_less_equal(self):
        node = Binary("<=", Number(5), Number(10))
        self.assertEqual(evaluate(node, self.resolver), True)
        node = Binary("<=", Number(10), Number(10))
        self.assertEqual(evaluate(node, self.resolver), True)

    def test_binary_greater_equal(self):
        node = Binary(">=", Number(10), Number(5))
        self.assertEqual(evaluate(node, self.resolver), True)
        node = Binary(">=", Number(10), Number(10))
        self.assertEqual(evaluate(node, self.resolver), True)

    def test_binary_comparison_with_errors(self):
        node = Binary("=", Number(10), Cell("Z999"))  # unknown cell -> 0
        self.assertEqual(evaluate(node, self.resolver), False)  # 10 != 0
        # Test with error in resolver
        resolver_that_raises = lambda addr: (_ for _ in ()).throw(KeyError(addr))
        node = Binary("=", Number(10), Cell("A1"))
        self.assertEqual(evaluate(node, resolver_that_raises), ERR_REF)  # right is ERR_REF, so result is ERR_REF

    def test_binary_string_concatenation_ampersand(self):
        # String concatenation
        node = Binary("&", Cell("B2"), Cell("B1"))  # "hello" & 5 -> "hello5"
        self.assertEqual(evaluate(node, self.resolver), "hello5")
        node = Binary("&", Number(1), Number(2))  # 1 & 2 -> "12"
        self.assertEqual(evaluate(node, self.resolver), "12")
        node = Binary("&", Cell("C1"), Cell("C2"))  # True & False -> "TrueFalse"
        self.assertEqual(evaluate(node, self.resolver), "TrueFalse")
        # With error: create a resolver that returns ERR_REF for unknown cells
        def error_resolver(addr):
            if addr == "Z999":
                return ERR_REF
            return self.resolver(addr)
        node = Binary("&", Cell("B2"), Cell("Z999"))  # "hello" & #REF! -> #REF!
        self.assertEqual(evaluate(node, error_resolver), ERR_REF)
        node = Binary("&", Cell("Z999"), Cell("B2"))  # #REF! & "hello" -> #REF!
        self.assertEqual(evaluate(node, error_resolver), ERR_REF)

    def test_function_call_sum(self):
        node = Call("SUM", (Number(1), Number(2), Number(3)))
        self.assertEqual(evaluate(node, self.resolver), 6)

    def test_function_call_average(self):
        node = Call("AVERAGE", (Number(10), Number(20)))
        self.assertEqual(evaluate(node, self.resolver), 15.0)

    def test_function_call_min(self):
        node = Call("MIN", (Number(5), Number(1), Number(3)))
        self.assertEqual(evaluate(node, self.resolver), 1)

    def test_function_call_max(self):
        node = Call("MAX", (Number(5), Number(1), Number(3)))
        self.assertEqual(evaluate(node, self.resolver), 5)

    def test_function_call_count(self):
        node = Call("COUNT", (Number(5), Number(1), Number(3)))
        self.assertEqual(evaluate(node, self.resolver), 3)

    def test_function_call_if_true(self):
        # IF(TRUE, 100, 10/0) should return 100 without evaluating the false branch
        condition = Number(1)  # non-zero is true
        then_branch = Number(100)
        else_branch = Binary("/", Number(10), Number(0))  # division by zero
        node = Call("IF", (condition, then_branch, else_branch))
        self.assertEqual(evaluate(node, self.resolver), 100)

    def test_function_call_if_false(self):
        # IF(FALSE, 10/0, 200) should return 200 without evaluating the true branch
        condition = Number(0)  # zero is false
        then_branch = Binary("/", Number(10), Number(0))  # division by zero
        else_branch = Number(200)
        node = Call("IF", (condition, then_branch, else_branch))
        self.assertEqual(evaluate(node, self.resolver), 200)

    def test_function_call_if_with_cell_reference(self):
        # IF(A1>15, "yes", "no") -> A1 is 10 -> 10>15 is false -> "no"
        condition = Binary(">", Cell("A1"), Number(15))
        then_branch = Cell("B2")  # "hello"
        else_branch = Cell("B1")  # 5
        node = Call("IF", (condition, then_branch, else_branch))
        self.assertEqual(evaluate(node, self.resolver), 5)

    def test_function_call_unknown(self):
        node = Call("UNKNOWN", (Number(1), Number(2)))
        self.assertEqual(evaluate(node, self.resolver), ERR_NAME)

    def test_nested_functions(self):
        # SUM(A1, AVERAGE(10, 20)) -> SUM(10, 15) -> 25
        inner = Call("AVERAGE", (Number(10), Number(20)))
        outer = Call("SUM", (Cell("A1"), inner))
        self.assertEqual(evaluate(outer, self.resolver), 25)

    def test_error_propagation(self):
        # If any argument is an error, the function should return that error
        node = Call("SUM", (Number(1), ERR_DIV0))
        self.assertEqual(evaluate(node, self.resolver), ERR_DIV0)

    def test_invalid_types_in_arithmetic(self):
        # hello + 10 -> #VALUE!
        node = Binary("+", Cell("B2"), Number(10))  # B2 is "hello"
        self.assertEqual(evaluate(node, self.resolver), ERR_VALUE)
        # 10 + hello -> #VALUE!
        node = Binary("+", Number(10), Cell("B2"))
        self.assertEqual(evaluate(node, self.resolver), ERR_VALUE)

    def test_invalid_types_in_comparison(self):
        # Comparing string and number with = or <> should work? Actually, in spreadsheets,
        # "hello"=10 is false, and "hello"<>"10" is true.
        # But note: our apply_comparison tries to convert to numbers first, and if that fails,
        # it compares as strings for = and <>.
        node = Binary("=", Cell("B2"), Number(10))  # "hello" = 10 -> false
        self.assertEqual(evaluate(node, self.resolver), False)
        node = Binary("<>", Cell("B2"), Number(10))  # "hello" <> 10 -> true
        self.assertEqual(evaluate(node, self.resolver), True)

        # For <, >, <=, >= between string and number, we should get ERR_VALUE because
        # we try to convert to numbers and fail, and then we don't do string comparison for these.
        node = Binary("<", Cell("B2"), Number(10))  # "hello" < 10 -> ERR_VALUE
        self.assertEqual(evaluate(node, self.resolver), ERR_VALUE)

    def test_function_concat(self):
        node = Call("CONCAT", (Cell("B2"), Cell("B1")))  # CONCAT("hello", 5) -> "hello5"
        self.assertEqual(evaluate(node, self.resolver), "hello5")
        node = Call("CONCAT", (Number(1), Number(2), Number(3)))  # "123"
        self.assertEqual(evaluate(node, self.resolver), "123")
        # With error
        def error_resolver(addr):
            if addr == "Z999":
                return ERR_DIV0
            return self.resolver(addr)
        node = Call("CONCAT", (Cell("B2"), Cell("Z999")))  # CONCAT("hello", #DIV/0!) -> #DIV/0!
        self.assertEqual(evaluate(node, error_resolver), ERR_DIV0)

    def test_function_len(self):
        node = Call("LEN", (Cell("B2"),))  # LEN("hello") -> 5
        self.assertEqual(evaluate(node, self.resolver), 5)
        node = Call("LEN", (Number(123),))  # LEN(123) -> 3
        self.assertEqual(evaluate(node, self.resolver), 3)
        node = Call("LEN", (Cell("C1"),))  # LEN(TRUE) -> 4
        self.assertEqual(evaluate(node, self.resolver), 4)
        # With error
        def error_resolver(addr):
            if addr == "Z999":
                return ERR_REF
            return self.resolver(addr)
        node = Call("LEN", (Cell("Z999"),))  # LEN(#REF!) -> #REF!
        self.assertEqual(evaluate(node, error_resolver), ERR_REF)
        # Wrong number of arguments
        node = Call("LEN", (Number(1), Number(2)))
        self.assertEqual(evaluate(node, self.resolver), ERR_VALUE)

    def test_function_upper(self):
        node = Call("UPPER", (Cell("B2"),))  # UPPER("hello") -> "HELLO"
        self.assertEqual(evaluate(node, self.resolver), "HELLO")
        node = Call("UPPER", (Cell("B1"),))  # UPPER(5) -> "5"
        self.assertEqual(evaluate(node, self.resolver), "5")
        # With error
        def error_resolver(addr):
            if addr == "Z999":
                return ERR_REF
            return self.resolver(addr)
        node = Call("UPPER", (Cell("Z999"),))  # UPPER(#REF!) -> #REF!
        self.assertEqual(evaluate(node, error_resolver), ERR_REF)
        # Wrong number of arguments
        node = Call("UPPER", (Number(1), Number(2)))
        self.assertEqual(evaluate(node, self.resolver), ERR_VALUE)

    def test_function_lower(self):
        node = Call("LOWER", (Cell("B2"),))  # LOWER("HELLO") -> "hello" (but note: B2 is "hello")
        self.assertEqual(evaluate(node, self.resolver), "hello")
        node = Call("LOWER", (Cell("B1"),))  # LOWER(5) -> "5"
        self.assertEqual(evaluate(node, self.resolver), "5")
        # With error
        def error_resolver(addr):
            if addr == "Z999":
                return ERR_REF
            return self.resolver(addr)
        node = Call("LOWER", (Cell("Z999"),))  # LOWER(#REF!) -> #REF!
        self.assertEqual(evaluate(node, error_resolver), ERR_REF)
        # Wrong number of arguments
        node = Call("LOWER", (Number(1), Number(2)))
        self.assertEqual(evaluate(node, self.resolver), ERR_VALUE)


if __name__ == "__main__":
    unittest.main()