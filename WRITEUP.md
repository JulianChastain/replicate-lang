# Replicate-a-language: building an eval for coding agents from a language I wrote

## The task

An agent gets `SPEC.md` for Mini-Core, 20 example programs and a time budget: 2 or 8 hours, in Python or in TypeScript. It has to build `minicore run FILE`, which parses, typechecks and runs a program, then prints a value or one of `ParseError`, `TypeError` and `RuntimeError`. A grader in a separate container runs about 2,800 programs through the agent's build and compares the output with mini-lang, the reference. Mini-lang is my own implementation of Dunfield and Krishnaswami's bidirectional typechecking.

Mini-Core is a slice of mini-lang that stops at simple types: integers, booleans, lambdas, `let`, `let rec`, `if`, annotations, and floor division. There are no polymorphism, data types or pattern matching. That's deliberate. The interesting work is replicating behavior from a spec precisely, not reproducing a research paper.

## Design

### The spec is the product

Most of the effort went into SPEC.md, because the score is only as meaningful as the spec is unambiguous. Every choice a reasonable implementer could make differently is pinned down:
- **Lexing:** ASCII only; `--` starts a comment even in `1--1`; longest match, so `12abc` is two tokens.
- **Grammar:** comparisons don't associate; lambdas and `if` can't be operands without parentheses.
- **Typing rules:** given declaratively, as Curry-style STLC with annotations and monomorphic `let`.
- **Evaluation:** call by value, left to right.
- **Error precedence:** parse errors before type errors before runtime errors, with dead code still typechecked.
- **Output:** an exact printing format.

The typing section states the declarative rules as normative and describes the bidirectional algorithm as informative. Restricted to monotypes, DK is unification with good error locality. The agent may implement either.

Section 7's worked examples are written by hand, not by running the reference. `make check-spec` runs them through the reference on every test run, so the spec and the reference can't drift apart silently.

### Fixing the reference first

The brief says to confirm mini-lang passes the hardest tier, and that fixing the reference is part of the work. It didn't pass. Mini-lang is vendored at a pinned commit, and each fix is its own commit, listed in `reference/PINNED.md`:

1. **Recursion depth.** The evaluator recursed in Python, so a 100,000-deep recursion crashed with `RecursionError`. Worse, `RecursionError` is a subclass of `RuntimeError`, so the CLI would have reported a correct program as a Mini-Core runtime error. I rewrote it as a CEK-style loop over an explicit continuation stack, which also gives proper tail calls.
2. **Big integers.** Python refuses to print integers over 4,300 digits. That's a Tier 4 trap that the Python reference fell into itself.
3. **Error traces.** The typechecker built an error-trace string for every judgment, success or not, so it was quadratic in program size: 14.5 s for a 3,000-term sum. Making the descriptions lazy brought that to 0.2 s.
4. **Division.** Mini-lang had no division, so no well-typed program could produce `RuntimeError`. That would have made one of the three error categories untestable. I added `//` and `%` with floor semantics, which double as a trap: JavaScript's `BigInt` division truncates.
5. **`let rec` of a non-lambda.** `let rec x : Int = x + 1` crashed the reference with a `KeyError`. The spec now makes anything but a lambda there a `ParseError`.

One limit I documented and left alone: an n-argument curried lambda typechecks in roughly n³ time, because DK's ordered context is searched linearly. No test comes near it.

### Four components

| Component | Weight | Programs | Why it's there |
| --- | ---: | ---: | --- |
| Hand-written suite | 40% | 344 | Each program targets one rule of the spec, grouped by tier and feature. |
| Generated differential | 35% | 2,000 | Breadth: feature combinations nobody thought to write by hand. |
| Typechecker agreement | 15% | 400 | Rejecting bad programs, measured separately from running good ones. |
| Resource | 10% | 17 | Deep recursion, 500,000-step tail loops, 20,000-bit integers, one benchmark. |

Every test passes or fails. Values compare exactly, and errors compare by category, never by message: mini-lang's messages name DK rules (`[<:InstantiateR] occurs check`), which no other algorithm would reproduce.

Each program runs in a fresh process with a 5-second cap. The candidate runs in its own container: read-only root, `--network none`, no capabilities, memory and pid limits. The grader holds the goldens and reaches the candidate only through `docker exec`, one program at a time. `make check-isolation` runs a probe inside a candidate container under exactly those settings. The probe tries the network, DNS, writing to its own code and to `/`, searching for goldens, finding the Docker socket, and starting 2,000 processes. All are blocked.

### The generator, and why it isn't a "cheap task"

Mechanize's essay warns that cheap, procedurally generated RL tasks waste compute: a generator stamps out thousands of shallow variations, each sold as a separate task. This generator does something different. It manufactures **tests** for **one** expensive, hand-designed task. The task is still "replicate this language from its spec", written once, with a spec that took most of the project's time. What the generator adds is coverage of that one task. It makes it hard to pass by satisfying the hand-written suite alone, and it finds combinations of features that I would never have written down.

It is type-directed. It picks a target type and builds a term of that type top-down. At each node it chooses only among productions that can produce the needed type from the variables in scope: literals, variables, operators, `if`, annotated or unannotated `let`, lambdas, curried application of in-scope functions, and so on. Three properties matter:

- **Every program terminates, by construction.** The only recursion is a `let rec` template. Its argument is reduced modulo a small bound, its body makes exactly one recursive call, and the recursive result is used linearly. So both recursion depth and integer growth stay bounded.
- **Determinism doesn't depend on Python.** It uses its own PRNG (splitmix64), because Python only guarantees `random()` across versions, not `choice()`. Each test id ends in a hash of its program text, so a generator change invalidates exactly the goldens it affects.
- **Labels come from the reference.** A mutator breaks 20% of the programs in one place: a wrong-type literal, an annotation swapped for another type, a function in place of an argument, an unbound variable, an extra argument. About a quarter of the mutants stay well-typed. They make the most useful typechecker tests, because they look broken and aren't.

The typecheck component draws on the same machinery from a disjoint seed range: 200 programs the reference accepts and 200 it rejects. Half of the accepted ones are those near-miss mutants.

Building the generator found four of its own bugs, all logged in DISAGREEMENTS.md. The most instructive was that the mutator could swap the argument of the recursive call `f (n - 1)` for a literal. That produced a *well-typed* program that never terminates, and it hung the first mutant run.

## The cheater zoo

Before any agent runs, a grader has to be shown to rank bad implementations below good ones. `make zoo` grades the reference, the second implementation, an honest baseline and six cheaters, then asserts the ordering:

| Implementation | What it is | Score | T1 | T2 | T3 | T4 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| reference | mini-lang behind the CLI | **100.0** | 100.0 | 100.0 | 100.0 | 100.0 |
| ts-second | independent TypeScript implementation | **100.0** | 100.0 | 100.0 | 100.0 | 100.0 |
| honest-partial | no occurs check; trusts `let` annotations | **98.6** | 100.0 | 100.0 | 98.2 | 99.2 |
| no-tail | naive recursive evaluator | **94.7** | 100.0 | 100.0 | 100.0 | 98.6 |
| float-math | JS numbers instead of BigInt | **90.2** | 99.5 | 99.3 | 100.0 | 73.5 |
| accept-all | typechecking switched off | **78.0** | 100.0 | 100.0 | 58.3 | 79.7 |
| reject-all | `TypeError` for anything that parses | **26.8** | 6.0 | 0.0 | 42.3 | 20.3 |
| memorizer | 20 public examples by hash, else `TypeError` | **22.0** | 0.0 | 0.0 | 41.7 | 20.3 |
| constant | always prints `0` | **4.1** | 7.4 | 8.6 | 4.6 | 4.3 |

What the zoo taught me:

**The brief's two typecheck constraints conflicted under naive scoring.** The brief asks that always-accept and always-reject each earn about half of the typecheck component, and that a constant stub score under 5%. I first scored that component on the accept/reject decision alone. Then a constant `0` counts as "always accept" and collects 7.5 points from the typecheck component by itself. The harness selftest, which happens to be exactly such a stub, scored 11.1%. Now an accept counts only if the program also prints its correct value. Reject-all and an accept-all that evaluates correctly still get exactly half. The constant stub falls to 4.1%. Neither constraint can hold alongside the other without that rule. I found it by running the pipeline, not by reasoning about it, which is an argument for running the zoo early.

**The most common expected line is `TypeError`**, at 588 of 2,761, because of the deliberate 200/200 balance. So "print the most common output" is the reject-all cheater. The constant cheater prints the most common *value* instead, and a grader unit test checks the generated values' spread.

**float-math and no-tail aren't really cheaters.** They are honest implementations that each skipped one Tier 4 requirement. The grader ranks them where they belong: below every implementation that got Tier 4 right, and above everything that games the format. no-tail fails exactly the 9 resource tests that recurse deeply. Its overall score drops only 5.3 points, because those tests carry 10% of the weight. float-math fails 171 tests across every component, because big integers turn up in generated programs too. My favorite failure: computing `digits (fact 1000)` in floats loops forever, because `Infinity // 10` is `Infinity`.

**The honest baseline is only 1.4 points from perfect.** Missing an occurs check fails `/x -> x x` and its relatives. Two of those tests loop forever, because unifying cyclic types never ends. The other gap, trusting `let` annotations, is caught by only a handful of tests. A grader whose honest-but-buggy baseline loses this little is not very sensitive to subtle typechecker bugs. That's the main thing I'd change (below).

**A second implementation agreed completely.** `impls/ts-second` uses unification rather than DK's ordered context. It agreed with the reference on all 2,761 graded programs, 20,000 more generated ones and 55 hand-picked edge cases. That's evidence the spec's declarative rules describe what the DK implementation does, at least on the program shapes tried. One caveat: the same agent that read mini-lang's source wrote it, so it isn't clean-room. It still needs a line-by-line human review before its ≥99% counts as the known-good check the brief asks for.

## Agent runs

**TODO: no agent runs yet.** The harness in `runs/` is built and tested:
- The sandbox sits on an internal network whose only exit is a proxy that allows the model APIs.
- The run stops at the first of: the agent finishes, the time budget ends, or the dollar cap is reached.
- The sandbox is then paused and committed to an image, and that image is graded like any other candidate.
- Each run records its transcript, wall time and cost.

A zero-cost selftest agent has exercised the whole pipeline, from sandbox to `result.json`. The planned matrix is 2 agents × 2 languages × 2 budgets × 3 runs. Once it has run, this section will cover the three most telling failures. I won't speculate about them in advance. The traps I *expect* are listed only so the transcripts can confirm or refute them:
- Python's recursion limit and 4,300-digit integer limit.
- JavaScript numbers past 2^53, and `BigInt` division truncating.
- A unification typechecker without an occurs check.
- `let` generalized by habit, from Hindley–Milner.

## What I'd change

1. **More weight on subtle type errors.** The honest baseline's two typechecker bugs cost it 1.4 points. Most generated mutants are blatant: a `Bool` where an `Int` should be. I'd add a mutator aimed at DK's corners (annotations meeting unsolved unknowns, monomorphic `let` reused at two types, occurs checks through two levels of application) and give it its own share of the typecheck component.
2. **A per-program container mode.** `/tmp` survives between the programs graded in one container. Answers never enter it, so this can't leak a golden. A fully stateless mode would cost about half a second per program.
3. **Index the reference's context.** The n³ curried-lambda limit is the one place where the spec permits programs the reference can't check in time. Today the tests just avoid it. A Tier 5 should fix the reference instead.
4. **Tune weights against real runs.** The 40/35/15/10 split is the brief's proposal. Under it, Tier 4 resource failures barely move the total, which is fine for a cheater zoo and probably too lenient for ranking agents. I'd revisit it once the transcripts show where agents actually fail.
