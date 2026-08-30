import unittest
from src.depgraph import DependencyGraph, extract_refs


class TestExtractRefs(unittest.TestCase):
    def test_extract_refs_simple(self):
        self.assertEqual(extract_refs("=A1+B1"), ["A1", "B1"])
        self.assertEqual(extract_refs("=A1"), ["A1"])
        self.assertEqual(extract_refs("=SUM(A1:A3)"), ["A1", "A2", "A3"])
        self.assertEqual(extract_refs("=A1:B2"), ["A1", "A2", "B1", "B2"])

    def test_extract_refs_case_insensitive(self):
        self.assertEqual(extract_refs("=a1+b2"), ["A1", "B2"])
        self.assertEqual(extract_refs("=SUM(a1:b2)"), ["A1", "A2", "B1", "B2"])

    def test_extract_refs_no_equals(self):
        self.assertEqual(extract_refs("A1+B1"), [])
        self.assertEqual(extract_refs(""), [])

    def test_extract_refs_complex(self):
        self.assertEqual(
            extract_refs("=A1+B2*SUM(C1:D2)+E3"),
            ["A1", "B2", "C1", "C2", "D1", "D2", "E3"]
        )


class TestDependencyGraph(unittest.TestCase):
    def setUp(self):
        self.graph = DependencyGraph()

    def test_set_formula_and_get_dependents(self):
        self.graph.set_formula("A1", "=B1+C1")
        self.assertEqual(self.graph.get_dependents("B1"), {"A1"})
        self.assertEqual(self.graph.get_dependents("C1"), {"A1"})
        self.assertEqual(self.graph.get_dependents("A1"), set())

        # Change formula
        self.graph.set_formula("A1", "=B1*2")
        self.assertEqual(self.graph.get_dependents("B1"), {"A1"})
        self.assertEqual(self.graph.get_dependents("C1"), set())
        self.assertEqual(self.graph.get_dependents("A1"), set())

        # Remove formula
        self.graph.set_formula("A1", "")
        self.assertEqual(self.graph.get_dependents("B1"), set())
        self.assertEqual(self.graph.get_dependents("C1"), set())

    def test_has_cycle(self):
        # No cycle
        self.graph.set_formula("A1", "=B1")
        self.graph.set_formula("B1", "=C1")
        self.assertFalse(self.graph.has_cycle("A1"))

        # Direct cycle
        self.graph.set_formula("A1", "=A1")
        self.assertTrue(self.graph.has_cycle("A1"))

        # Indirect cycle
        self.graph.set_formula("B1", "=A1")  # Now A1->B1 and B1->A1
        self.assertTrue(self.graph.has_cycle("A1"))
        self.assertTrue(self.graph.has_cycle("B1"))

        # Longer cycle
        self.graph.set_formula("C1", "=D1")
        self.graph.set_formula("D1", "=A1")  # A1->B1->A1 already, plus C1->D1->A1
        # Actually, we have A1->B1, B1->A1 (cycle) and C1->D1->A1. The cycle is still A1<->B1.
        self.assertTrue(self.graph.has_cycle("C1"))  # Because from C1 we can reach the cycle A1<->B1

        # Reset and test a longer chain without cycle
        self.graph = DependencyGraph()
        self.graph.set_formula("A1", "=B1")
        self.graph.set_formula("B1", "=C1")
        self.graph.set_formula("C1", "=D1")
        self.assertFalse(self.graph.has_cycle("A1"))

        # Now create a cycle: D1->A1
        self.graph.set_formula("D1", "=A1")
        self.assertTrue(self.graph.has_cycle("A1"))

    def test_recalc_order(self):
        # Simple chain: A1 -> B1 -> C1
        self.graph.set_formula("B1", "=A1")
        self.graph.set_formula("C1", "=B1")
        # Changed cell A1: affectees are B1 and C1, order should be B1 then C1 (dependencies first)
        self.assertEqual(self.graph.recalc_order("A1"), ["B1", "C1"])
        # Changed cell B1: affectees are C1
        self.assertEqual(self.graph.recalc_order("B1"), ["C1"])
        # Changed cell C1: no affectees
        self.assertEqual(self.graph.recalc_order("C1"), [])

        # Diamond dependency: A1 -> B1, A1 -> C1, B1 -> D1, C1 -> D1
        self.graph.set_formula("B1", "=A1")
        self.graph.set_formula("C1", "=A1")
        self.graph.set_formula("D1", "=B1+C1")
        # Changed cell A1: affectees are B1, C1, D1. Order: B1 and C1 can be in any order, but both before D1.
        result = self.graph.recalc_order("A1")
        self.assertEqual(set(result), {"B1", "C1", "D1"})
        self.assertTrue(result.index("B1") < result.index("D1"))
        self.assertTrue(result.index("C1") < result.index("D1"))

        # After changing B1, we should update the graph and test again
        self.graph.set_formula("B1", "=E1")  # Now B1 depends on E1, not A1
        # Now the diamond is broken: A1->C1->D1 and A1->? (B1 no longer depends on A1) and E1->B1->D1
        # Changed cell A1: affectees are C1, D1 (since B1 no longer depends on A1)
        result = self.graph.recalc_order("A1")
        self.assertEqual(set(result), {"C1", "D1"})
        self.assertTrue(result.index("C1") < result.index("D1"))

    def test_full_topological_order(self):
        # Empty graph
        self.assertEqual(self.graph.full_topological_order(), [])

        # Independent nodes
        self.graph.set_formula("A1", "=B1")
        self.graph.set_formula("C1", "=D1")
        # Note: B1 and D1 have no formulas, so they are not in the graph as keys?
        # But they are in the dependents graph.
        # The full_topological_order should include all nodes that appear in either deps or dependents.
        # We have:
        #   deps: { "A1": {"B1"}, "C1": {"D1"} }
        #   dependents: { "B1": {"A1"}, "D1": {"C1"} }
        # So all nodes: A1, B1, C1, D1
        # There are no edges between the two chains, so order can be [A1, B1, C1, D1] or [C1, D1, A1, B1] etc.
        result = self.graph.full_topological_order()
        self.assertEqual(set(result), {"A1", "B1", "C1", "D1"})
        # A1 must come after B1? No: edge is A1 depends on B1, so B1 must come before A1.
        # Similarly, D1 must come before C1.
        self.assertTrue(result.index("B1") < result.index("A1"))
        self.assertTrue(result.index("D1") < result.index("C1"))

    def test_get_recalc_order_metrics(self):
        # Test that the metrics method returns the same order length as recalc_order and a non-negative time
        self.graph.set_formula("B1", "=A1")
        self.graph.set_formula("C1", "=B1")
        order = self.graph.recalc_order("A1")
        num_affected, elapsed = self.graph.get_recalc_order_metrics("A1")
        self.assertEqual(num_affected, len(order))
        self.assertGreaterEqual(elapsed, 0.0)

        # Test with no affectees: fresh graph
        self.graph = DependencyGraph()
        self.graph.set_formula("A1", "=5")
        num_affected, elapsed = self.graph.get_recalc_order_metrics("A1")
        self.assertEqual(num_affected, 0)
        self.assertGreaterEqual(elapsed, 0.0)


if __name__ == "__main__":
    unittest.main()