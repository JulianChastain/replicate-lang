# Disagreements

Every time two sources of truth disagreed while building this eval, it is logged here. The sources are the reference (mini-lang), the spec, the hand-written expectations, the second implementation (`impls/ts-second`) and the generator. Each entry is triaged into one of five classes:

| Class | Meaning | Fixed in |
| --- | --- | --- |
| **reference bug** | mini-lang does the wrong thing on a valid Mini-Core program | `reference/` (PINNED.md lists the patches) |
| **spec ambiguity** | SPEC.md allowed more than one reading, or none | SPEC.md, and the gate in `reference/minicore.py` |
| **candidate bug** | `ts-second` (or another candidate) is wrong | the candidate |
| **test bug** | a hand-written expectation was wrong | `tests/` |
| **generator bug** | the generator produced a program it shouldn't have | `generator/` |

The goldens are always the reference's outputs. A disagreement is only resolved when the reference, the spec and the test say the same thing.

## Log

| # | Found by | What disagreed | Class | Resolution |
| --- | --- | --- | --- | --- |
| 1 | probing the reference with 100,000-deep recursion | Upstream `eval` recursed in Python, so `sum 100000` died with `RecursionError`. The CLI would have reported that as a Mini-Core `RuntimeError`, when the spec says the program has a value. | reference bug | Evaluator rewritten on an explicit continuation stack, which also gives proper tail calls (246d33c). The CLI refuses to report `RecursionError` as a runtime error. |
| 2 | `pow 2 20000`, 5,000-digit literals | Python's 4,300-digit int↔str limit raised `ValueError` on big literals and big results. | reference bug | `sys.set_int_max_str_digits(0)` in the CLI (d3ca37c) |
| 3 | 1,000-deep parentheses, `1 + 1 + …` ×3000, 1,500 nested lets | The parser and typechecker overflowed Python's 1,000-frame stack. | reference bug | The CLI runs on a 512 MB-stack thread with a recursion limit of 10^6 (d3ca37c). SPEC.md §8 now promises 1,000 levels of nesting. |
| 4 | timing the 3,000-term sum | The typechecker took 14.5 s. It formatted the full error-trace string for every `check` call, success or not, which made it quadratic. | reference bug (performance) | Descriptions built only when an error passes through (d3ca37c): 0.2 s. |
| 5 | timing curried lambdas | Applying an n-argument unannotated lambda takes roughly n³ time: 50 arguments 0.9 s, 100 arguments 8 s, 200 arguments 101 s. The ordered context is searched linearly. | reference limitation, not fixed | Documented in PINNED.md. No test comes close; the generator nests a handful of lambdas at most. **Open question:** SPEC.md §8 bounds nesting depth and line length, but a 4,000-character line can hold a 300-argument lambda that the reference could not check in 5 s. A Tier 5 should either index the context or tighten §8. |
| 6 | probing `let rec x : Int = x + 1 in x` | The reference crashed with `KeyError`: mini-lang evaluates a recursive binding's value before binding its name, so only a lambda is safe there. | reference bug, and spec ambiguity | The spec now requires the right side of `let rec` to be a lambda, possibly in parentheses, and anything else is a `ParseError`. The CLI gate enforces it (3adaacb). The alternatives were to give non-lambda `let rec` a semantics, which the reference doesn't have, or to make it a `TypeError`, which isn't a typing property. |
| 7 | reading `lexer.py` | mini-lang's lexer uses `str.isnumeric()`, so `²` lexes as a digit and then crashes `int()`. Unicode letters lex as identifiers. | reference bug, and spec ambiguity | SPEC.md §2: source is ASCII, and any non-ASCII byte, comments included, is a `ParseError`. The CLI checks this before lexing (b4c4709). |
| 8 | building the suite goldens | `higher_order/function_table`: I expected 21, the reference printed 30. `pick 1 2 * 4` is `(pick 1 2) * 4 = 16`, not `pick 1 (2 * 4)`. | test bug | Expectation corrected to 30. Application binds tighter than `*`, as §3 says. |
| 9 | building the suite goldens | `monomorphic_let/id_function_type_ok`: I expected 7, the reference said `TypeError`. `id (/n -> n + 1) (id 6)` uses the let-bound `id` at both (Int→Int)→(Int→Int) and Int→Int. | test bug | The reference is right: `let` is monomorphic (§4.2). Renamed `id_at_function_and_int`, now expecting `TypeError`. |
| 10 | building the Tier 4 goldens | `floor_division/digit_sum_of_negative` timed out on the reference. With floor division, `-1 // 10 = -1`, so the digit-sum recursion never reaches 0. My expectation, 9, assumed it would. Under truncating division it would terminate. | test bug | Replaced by `repeated_halving_of_negative`, which terminates either way: -1 under floor division, 0 under truncation. |
| 11 | the generator's first well-typedness check | Seeds 397 and 483 produced ill-typed "well-typed" programs: the `let rec` template reused an in-scope name for the recursive function, capturing a variable that the body referred to. | generator bug | `let rec` names are always fresh (a8763f6). |
| 12 | the first mutant run | It hung. Replacing the argument of the recursive call `f (n - 1)` with a literal makes a *well-typed* program that never terminates. | generator bug | The mutator never touches the recursive call (a8763f6). The goldens builder reports any reference timeout as an error. |
| 13 | mutant outcome counts | 112 of 3,000 mutants were `ParseError`s containing `,`. The subterm walker descended into `Lit.value`, a raw Python int, and the mutator wrapped it in an application that printed as Python's dataclass repr. | generator bug | The walker visits only AST nodes (a8763f6). |
| 14 | generator tests | Some mutations changed nothing, such as replacing `True` with `True`. | generator bug | `mutate` retries until the term changes (9a6005f). |
| 15 | first full differential run, `ts-second` against the reference | No disagreement on the 2,761 graded programs, 20,000 more generated programs and mutants (seeds 100000-109999), or 55 hand-picked lexical and typing edge cases. | none | Recorded because a clean sweep is itself a result. It argues that DK restricted to monotypes decides exactly Curry-style STLC with annotations and monomorphic `let`, which is what §4.2 claims, at least on the program shapes tried. It also means the hand-written Tier 3 suite should keep growing in the DK-specific corners: existentials solved inside `if` branches, and annotations meeting unsolved unknowns. |

## Not disagreements, but decided here

- **Error categories, not messages.** mini-lang's messages name DK rules (`[<:InstantiateR] occurs check …`), and a unification checker can't reproduce them. Only the category is graded, and the public `.expected` files show only the category.
- **"Constant" versus "reject-all".** `TypeError` is by far the most common expected output: 588 of 2,761 graded programs, because the typecheck component is balanced 200/200 on purpose. So a stub that prints the most common expected *line* is the reject-all stub (26.8%). The zoo runs both: `constant` prints the most common *value*, `0`, and `reject-all` covers the most common line.
- **What counts as "accept" in the typecheck component.** At first, any line other than `TypeError` counted as accepting a well-typed program. The pipeline selftest, a stub that prints `0`, then scored 11.1%: half of the typecheck component came free, because a constant is an "always accept". Now an accept counts only if the program also prints its correct value. Reject-all and a correctly evaluating accept-all still score exactly half of the component, as the brief asks, and the constant stub fell to 4.1%, under the 5% bar. Both of the brief's constraints can only hold together under this rule.
