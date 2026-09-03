# The pinned reference

`mini-lang/` is a vendored copy of
[JulianChastain/mini-lang](https://github.com/JulianChastain/mini-lang) at

    fff9afacaec42cfba732a07be52d47168c090afb  (v0.2.1 + CI update, 2026-08-11)

taken with `git archive fff9afa` (the GitHub Actions workflow and lockfile
are left out). Every change made here after that is its own commit in this
repo, so `git log -- reference/mini-lang` is the full list of patches on top
of upstream.

## Patches

1. **Evaluator on an explicit stack** (`evaluator.py`). Upstream `eval`
   recursed in Python, so a Mini-Core program recursing a few hundred
   frames deep crashed with `RecursionError`, which the wrapper would
   have reported as a Mini-Core `RuntimeError`. `eval` is now a loop over
   a stack of continuation frames: recursion depth is bounded by memory,
   and tail calls run in constant space. It also dispatches on node class
   with `is` instead of `match`, which made it about 4x faster.
   Semantics are unchanged; the upstream test suite still passes.

2. **Large inputs** (`../minicore.py`, `errors.py`, `type_checker.py`).
   - Python refuses to convert integers over 4300 digits to or from
     strings, so big literals and big results crashed. The CLI lifts the
     limit with `sys.set_int_max_str_digits(0)`.
   - The lexer, parser and typechecker recurse on the syntax tree. The CLI
     runs on a thread with a 512 MB stack and a recursion limit of 10^6,
     so 1000-deep nesting works.
   - Typechecking was quadratic in program size: `check` printed the whole
     expression it was checking into an error-trace string on every call,
     failure or not. `rule_frame` now also takes a function that builds
     the description, and the typechecker passes one, so the string is
     only built when an error passes through. A 3000-term sum went from
     14.5 s to 0.2 s.
3. **`//` and `%`** (`lexer.py`, `parser.py`, `type_checker.py`,
   `evaluator.py`). Upstream had only `+ - * == <`, so no well-typed
   Mini-Core program could fail at run time and the `RuntimeError`
   category would have been empty. Both are `Int -> Int -> Int`, at the
   precedence of `*`, rounding toward negative infinity (Python's
   semantics). Dividing by zero raises `DivisionByZero`, a
   `RuntimeError`. The operator is `//` because `/` already starts a
   lambda.

## Known limits (not fixed)

- **Long curried lambdas typecheck in roughly cubic time.** The ordered
  context is a tuple searched linearly (`Context.solution`, `_index`), and
  an n-argument unannotated lambda puts O(n) existentials in it, each
  solved and applied over and over. Applying a 50-argument lambda takes
  0.9 s; 100 arguments take 8 s. Fixing this means indexing the context,
  a bigger change than the eval needs, so test programs stay well under
  it (the generator nests at most a handful of lambdas).
- **Tail loops cost about 2 us per iteration**, so a 10^6-iteration loop
  takes about 2.2 s, too close to the grader's 5 s cap once programs run
  in parallel. Resource tests stay at 500,000 iterations, and SPEC.md
  promises no more.
