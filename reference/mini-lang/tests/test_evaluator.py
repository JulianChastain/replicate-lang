import unittest
from lexer import lex
from evaluator import eval, Closure
from parser import Var, Lam, App, Parser


class TestEvaluator(unittest.TestCase):
    def test_eval_var(self):
        self.assertEqual(eval(Var("x"), {"x": "test_val"}), "test_val")

    def test_eval_lam(self):
        lam = Lam("x", Var("y"))
        closure = eval(lam, {"y": "captured"})
        self.assertTrue(isinstance(closure, Closure))
        self.assertEqual(closure.param, "x")
        self.assertEqual(closure.env, {"y": "captured"})

    def test_lexical_scoping(self):
        # This test ensures that lexical scoping is used rather than dynamic scoping.
        # We evaluate the expression: ((\x -> (\y -> x)) a) b
        # With initial environment: a = "lexical_value", b = "dynamic_value"
        # The result should be "lexical_value" if scope is captured statically.
        expr = App(
            func=App(func=Lam("x", Lam("y", Var("x"))), arg=Var("a")), arg=Var("b")
        )
        env = {"a": "lexical_value", "b": "dynamic_value"}

        result = eval(expr, env)
        self.assertEqual(result, "lexical_value")


class TestIntegration(unittest.TestCase):
    def test_pipeline_identity_plus_one(self):
        source = "(/x -> x + 1) 2"
        tokens = lex(source)
        ast = Parser(tokens)()
        result = eval(ast, {})
        self.assertEqual(result, 3)

    def test_pipeline_precedence(self):
        # (\f -> f 1 + 2) (\x -> x + x)
        # If `f 1 + 2` means `(f 1) + 2`: (1+1) + 2 = 4
        # If `f 1 + 2` means `f (1 + 2)`: (3 + 3) = 6
        source = "(/f -> f 1 + 2) (/x -> x + x)"
        result = eval(Parser(lex(source))(), {})
        self.assertEqual(result, 4)

    def test_eval_let(self):
        self.assertEqual(eval(Parser(lex("let x = 20 in x + x + 2"))(), {}), 42)

    def test_eval_let_is_lexically_scoped(self):
        src = "let x = 1 in let f = /y -> x in let x = 2 in f 0"
        self.assertEqual(eval(Parser(lex(src))(), {}), 1)

    def test_eval_erases_annotation(self):
        self.assertEqual(eval(Parser(lex("((/x -> x + 1) : Int -> Int) 2"))(), {}), 3)


if __name__ == "__main__":
    unittest.main()


class TestDivision(unittest.TestCase):
    """`//` and `%` round toward negative infinity (added in replicate-lang)."""

    def run_int(self, src):
        from program import Session
        session = Session.with_prelude()
        from parser import Parser
        from lexer import lex
        expr = Parser(lex(src))()
        return session.evaluate(expr).value

    def test_floor_semantics(self):
        cases = {"7 // 2": 3, "0 - 7 // 2": -3, "(0 - 7) // 2": -4, "7 // (0 - 2)": -4,
                 "7 % 2": 1, "(0 - 7) % 2": 1, "7 % (0 - 2)": -1, "(0 - 7) % (0 - 2)": -1}
        for src, want in cases.items():
            with self.subTest(src=src):
                self.assertEqual(self.run_int(src), want)

    def test_precedence_matches_star(self):
        self.assertEqual(self.run_int("1 + 7 // 2 * 3"), 10)
        self.assertEqual(self.run_int("2 * 7 % 4"), 2)

    def test_division_by_zero(self):
        from evaluator import DivisionByZero
        for src in ("1 // 0", "1 % 0", "1 // (2 - 2)"):
            with self.subTest(src=src):
                with self.assertRaises(DivisionByZero):
                    self.run_int(src)

    def test_lambda_still_lexes(self):
        self.assertEqual(self.run_int("(/x -> x // 2) 9"), 4)
