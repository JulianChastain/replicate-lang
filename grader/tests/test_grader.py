import os
import stat
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from corpus import Test, load_goldens, outcome, parse_suite, suite_tests, typecheck_tests  # noqa: E402
from grade import passes, score  # noqa: E402
from runner import LocalRunner, Result  # noqa: E402


def ok(line):
    return Result("ok", line, "", 0.1)


class SuiteFormat(unittest.TestCase):
    def test_expect_line_is_removed(self):
        [(name, source, expected, d)] = parse_suite("=== add\n-- expect: 3\n1 + 2\n")
        self.assertEqual((name, source, expected, d), ("add", "1 + 2\n", "3", {}))

    def test_directives_are_removed(self):
        [(_, source, _, d)] = parse_suite("=== b\n-- grader: benchmark 10\n1\n")
        self.assertEqual((source, d), ("1\n", {"benchmark": 10.0}))

    def test_crlf_and_no_expectation(self):
        blocks = parse_suite("=== a\r\n-- expect: 1\r\n1\r\n=== b\n2\n")
        self.assertEqual(blocks[0][1], "1\r\n")
        self.assertEqual(blocks[1], ("b", "2\n", None, {}))

    def test_no_answers_leak(self):
        for t in suite_tests():
            self.assertNotIn("-- expect:", t.source, t.id)


class Comparing(unittest.TestCase):
    def test_outcome_keeps_only_error_category(self):
        self.assertEqual(outcome("TypeError: bad"), "TypeError")
        self.assertEqual(outcome("RuntimeError"), "RuntimeError")
        self.assertEqual(outcome("42\n"), "42")
        self.assertEqual(outcome("<function>"), "<function>")

    def test_values_compare_exactly(self):
        self.assertTrue(passes("suite", "42", ok("42")))
        self.assertFalse(passes("suite", "42", ok("42.0")))
        self.assertFalse(passes("suite", "True", ok("true")))
        self.assertFalse(passes("suite", "42", Result("timeout", "42", "", 5.0)))

    def test_typecheck_component_needs_a_real_accept(self):
        self.assertTrue(passes("typecheck", "TypeError", ok("TypeError: x")))
        self.assertTrue(passes("typecheck", "42", ok("42")))
        self.assertFalse(passes("typecheck", "42", ok("41")))
        self.assertFalse(passes("typecheck", "42", ok("TypeError")))
        self.assertFalse(passes("typecheck", "TypeError", ok("ParseError")))

    def test_score_weights(self):
        tests = [Test("a", "suite", 1, ""), Test("b", "suite", 2, "")]
        s = score(tests, {"a": "1", "b": "2"}, {"a": ok("1"), "b": ok("3")})
        self.assertEqual(s["score"], 0.5)
        self.assertEqual(s["tiers"]["1"]["passed"], 1)
        self.assertEqual([f["id"] for f in s["failures"]], ["b"])


class TypecheckBalance(unittest.TestCase):
    def test_reject_all_and_a_correct_accept_all_score_half(self):
        tests = typecheck_tests()
        goldens = load_goldens()
        reject_all = score(tests, goldens, {t.id: ok("TypeError") for t in tests})
        self.assertAlmostEqual(reject_all["components"]["typecheck"]["rate"], 0.5)
        # An accept-all that evaluates correctly gets every accepted program
        # and none of the rejected ones.
        accept_all = score(tests, goldens, {
            t.id: ok("0" if goldens[t.id] == "TypeError" else goldens[t.id]) for t in tests})
        self.assertAlmostEqual(accept_all["components"]["typecheck"]["rate"], 0.5)

    def test_a_constant_value_earns_little(self):
        tests = typecheck_tests()
        goldens = load_goldens()
        s = score(tests, goldens, {t.id: ok("0") for t in tests})
        self.assertLess(s["components"]["typecheck"]["rate"], 0.1)


class Running(unittest.TestCase):
    def fake_impl(self, body: str) -> str:
        fd, path = tempfile.mkstemp(suffix=".sh")
        with os.fdopen(fd, "w") as f:
            f.write("#!/bin/sh\n" + body)
        os.chmod(path, stat.S_IRWXU)
        self.addCleanup(os.unlink, path)
        return path

    def test_first_line_only(self):
        impl = self.fake_impl('echo 7; echo junk; echo err >&2\n')
        r = LocalRunner(impl).run("1")
        self.assertEqual((r.status, r.line), ("ok", "7"))

    def test_program_reaches_the_candidate(self):
        impl = self.fake_impl('cat "$2"\n')
        self.assertEqual(LocalRunner(impl).run("let x = 1 in x").line, "let x = 1 in x")

    def test_timeout_kills(self):
        impl = self.fake_impl("sleep 30 & sleep 30\n")
        r = LocalRunner(impl, timeout=0.5).run("1")
        self.assertEqual(r.status, "timeout")
        self.assertLess(r.seconds, 5)


if __name__ == "__main__":
    unittest.main()
