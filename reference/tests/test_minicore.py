import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from minicore import run  # noqa: E402

sys.set_int_max_str_digits(0)


def category(src: str) -> str:
    return run(src).split(":")[0]


class Values(unittest.TestCase):
    def test_arithmetic(self):
        self.assertEqual(run("1 + 2 * 3 - 4"), "3")

    def test_booleans_print_capitalized(self):
        self.assertEqual(run("if 1 < 2 then True else False"), "True")
        self.assertEqual(run("3 == 4"), "False")

    def test_functions_print_as_function(self):
        self.assertEqual(run("/x -> x"), "<function>")
        self.assertEqual(run("let add = /x -> /y -> x + y in add 1"), "<function>")

    def test_let_rec(self):
        src = "let rec f : Int -> Int = /n -> if n == 0 then 1 else n * f (n - 1) in f 20"
        self.assertEqual(run(src), "2432902008176640000")

    def test_negative_results(self):
        self.assertEqual(run("0 - 5"), "-5")


class Gate(unittest.TestCase):
    """mini-lang features outside Mini-Core are parse errors."""

    def test_rejects_mini_lang_extras(self):
        for src in [
            "(1, 2)",
            "[1, 2]",
            "match 1 with | _ -> 2",
            "let f : forall a. a -> a = /x -> x in f 1",
            "let f : a -> a = /x -> x in f 1",
            "Nil",
            "Some 1",
            "Tuple2 1 2",
            "let x : List Int = 1 in x",
            "type T = A",
            "let x = 1",
        ]:
            with self.subTest(src=src):
                self.assertEqual(category(src), "ParseError")

    def test_non_ascii(self):
        self.assertEqual(category("1 + ²"), "ParseError")

    def test_let_rec_needs_annotation(self):
        self.assertEqual(category("let rec f = /x -> x in f"), "ParseError")

    def test_let_rec_binds_a_lambda(self):
        for src in ["let rec x : Int = x + 1 in x", "let rec f : Int -> Int = f in f 1",
                    "let rec f : Int = 3 in f",
                    "let rec f : Int -> Int = (/x -> x : Int -> Int) in f 1"]:
            with self.subTest(src=src):
                self.assertEqual(category(src), "ParseError")
        self.assertEqual(run("let rec f : Int -> Int = (/x -> x) in f 1"), "1")

    def test_comparisons_do_not_chain(self):
        self.assertEqual(category("1 < 2 < 3"), "ParseError")

    def test_bool_annotation_is_allowed(self):
        self.assertEqual(run("((/x -> x) : Bool -> Bool) True"), "True")


class Types(unittest.TestCase):
    def test_ill_typed(self):
        for src in [
            "True + 1",
            "True == True",
            "x",
            "1 2",
            "if 1 then 2 else 3",
            "if True then 1 else False",
            "let id = /x -> x in if id True then id 1 else 2",
            "((/x -> x) : Bool -> Bool) 3",
            "/x -> x x",
        ]:
            with self.subTest(src=src):
                self.assertEqual(category(src), "TypeError")

    def test_dead_code_is_still_checked(self):
        self.assertEqual(category("if True then 1 else True + 1"), "TypeError")

    def test_prelude_names_are_unbound(self):
        self.assertEqual(category("not True"), "TypeError")


class Cli(unittest.TestCase):
    def test_run_file(self):
        with tempfile.NamedTemporaryFile("w", suffix=".mc", delete=False) as f:
            f.write("-- a comment\n40 + 2\n")
        try:
            out = subprocess.run(
                [os.path.join(os.path.dirname(HERE), "minicore"), "run", f.name],
                capture_output=True, text=True, check=True,
            )
            self.assertEqual(out.stdout, "42\n")
        finally:
            os.unlink(f.name)


if __name__ == "__main__":
    unittest.main()


class DeepRecursion(unittest.TestCase):
    """The evaluator keeps its own stack (PINNED.md, patch 1)."""

    def test_non_tail_recursion_100k_deep(self):
        src = "let rec sum : Int -> Int = /n -> if n == 0 then 0 else n + sum (n - 1) in sum 100000"
        self.assertEqual(run(src), "5000050000")

    def test_tail_loop(self):
        src = (
            "let rec loop : Int -> Int -> Int = /n -> /acc ->"
            " if n == 0 then acc else loop (n - 1) (acc + n) in loop 100000 0"
        )
        self.assertEqual(run(src), "5000050000")


class LargeInputs(unittest.TestCase):
    """PINNED.md, patch 2. These go through the CLI, which sets the limits."""

    def run_cli(self, src: str) -> str:
        with tempfile.NamedTemporaryFile("w", suffix=".mc", delete=False) as f:
            f.write(src)
        try:
            out = subprocess.run(
                [os.path.join(os.path.dirname(HERE), "minicore"), "run", f.name],
                capture_output=True, text=True, timeout=30,
            )
            return out.stdout.strip()
        finally:
            os.unlink(f.name)

    def test_huge_result(self):
        src = "let rec pow : Int -> Int -> Int = /b -> /e -> if e == 0 then 1 else b * pow b (e - 1) in pow 2 20000"
        self.assertEqual(self.run_cli(src), str(2**20000))

    def test_huge_literal(self):
        n = 10**5000 + 7
        self.assertEqual(self.run_cli(f"{n} - 7"), str(10**5000))

    def test_long_sum(self):
        self.assertEqual(self.run_cli(" + ".join(["1"] * 3000)), "3000")

    def test_deep_parentheses(self):
        self.assertEqual(self.run_cli("(" * 1000 + "1" + ")" * 1000), "1")

    def test_nested_ifs(self):
        src = "if True then " * 1000 + "1" + " else 0" * 1000
        self.assertEqual(self.run_cli(src), "1")


class Division(unittest.TestCase):
    """PINNED.md, patch 3."""

    def test_floor_division(self):
        self.assertEqual(run("(0 - 7) // 2"), "-4")
        self.assertEqual(run("(0 - 7) % 2"), "1")

    def test_division_by_zero_is_a_runtime_error(self):
        self.assertEqual(category("1 // 0"), "RuntimeError")
        self.assertEqual(category("let f = /x -> 10 % x in f 0"), "RuntimeError")

    def test_type_error_beats_runtime_error(self):
        self.assertEqual(category("if 1 // 0 == 0 then 1 else True"), "TypeError")

    def test_dead_division_is_fine(self):
        self.assertEqual(run("if False then 1 // 0 else 2"), "2")
