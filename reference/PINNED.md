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
