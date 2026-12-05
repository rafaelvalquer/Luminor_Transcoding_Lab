from collections import Counter
from itertools import permutations
import unittest

from tools.measure_research import compiler_trial_order


class CompilerTrialOrderTests(unittest.TestCase):
    def test_complete_design_balances_positions_and_predecessors(self):
        for size in range(2, 9):
            with self.subTest(size=size):
                order = list(range(size))
                replicates = 2 if size % 2 else 1
                rows = [compiler_trial_order(order, rep, 'balanced')
                        for rep in range(1, size * replicates + 1)]
                for row in rows:
                    self.assertEqual(sorted(row), order)
                for position in range(size):
                    self.assertEqual(Counter(row[position] for row in rows), dict.fromkeys(order, replicates))
                adjacent = Counter(pair for row in rows for pair in zip(row, row[1:]))
                self.assertEqual(adjacent, dict.fromkeys(permutations(order, 2), replicates))

    def test_default_order_keeps_parity_and_balanced_can_resume_mid_cycle(self):
        order = ['bcg729', 'C7', 'short-term']
        self.assertEqual(compiler_trial_order(order, 9, 'alternating'), order)
        self.assertEqual(compiler_trial_order(order, 10, 'alternating'), order[::-1])
        self.assertEqual(compiler_trial_order(order, 10, 'balanced'), order[::-1])
        self.assertEqual(compiler_trial_order(order, 12, 'balanced'), ['C7', 'bcg729', 'short-term'])
