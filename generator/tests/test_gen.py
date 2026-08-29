import os
import sys
import threading
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [os.path.dirname(HERE), os.path.join(ROOT, "reference")]

import gen  # noqa: E402
from minicore import run  # noqa: E402

sys.set_int_max_str_digits(0)


def category(src):
    head = run(src).split(":")[0]
    return head if head in ("ParseError", "TypeError", "RuntimeError") else "value"


class Rng(unittest.TestCase):
    def test_splitmix64_reference_value(self):
        # The first output of splitmix64 seeded with 0, from the published
        # reference implementation.
        self.assertEqual(gen.Rng(0).next(), 0xE220A8397B1DCDAF)

    def test_deterministic(self):
        self.assertEqual(gen.program(1234), gen.program(1234))
        self.assertEqual(gen.mutant(1234), gen.mutant(1234))


class Generated(unittest.TestCase):
    N = 300

    def test_programs_are_well_typed(self):
        bad = [s for s in range(self.N) if category(gen.program(s)) in ("ParseError", "TypeError")]
        self.assertEqual(bad, [])

    def test_mutants_differ_and_mostly_fail_to_typecheck(self):
        cats = []
        for s in range(self.N):
            self.assertNotEqual(gen.program(s), gen.mutant(s))
            cats.append(category(gen.mutant(s)))
        self.assertGreater(cats.count("TypeError"), self.N * 0.6)

    def test_values_are_spread_out(self):
        outs = [run(gen.program(s)) for s in range(self.N)]
        most = max(outs.count(o) for o in set(outs))
        self.assertLess(most, self.N * 0.10)

    def test_printer_parenthesizes(self):
        e = gen.Bin("-", gen.Lit(1), gen.Bin("-", gen.Lit(2), gen.Lit(3)))
        self.assertEqual(gen.show(e), "1 - (2 - 3)")
        e = gen.App(gen.Lam("x", gen.Var("x")), gen.If(gen.BoolLit(True), gen.Lit(1), gen.Lit(2)))
        self.assertEqual(gen.show(e), "(/x -> x) (if True then 1 else 2)")
        t = gen.Arrow(gen.Arrow(gen.INT, gen.INT), gen.BOOL)
        self.assertEqual(gen.show_type(t), "(Int -> Int) -> Bool")


def big_stack_main():
    threading.stack_size(1 << 27)
    sys.setrecursionlimit(100_000)
    result = []
    t = threading.Thread(target=lambda: result.append(unittest.main(exit=False).result.wasSuccessful()))
    t.start()
    t.join()
    sys.exit(0 if result and result[0] else 1)


if __name__ == "__main__":
    big_stack_main()
