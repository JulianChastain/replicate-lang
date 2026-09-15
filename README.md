# replicate-lang

**An eval for coding agents: rebuild a programming language from its spec.**

The agent gets a written specification for **Mini-Core**, 20 example programs and a fixed time budget, and must build an interpreter and typechecker. Mini-Core is a simply typed functional language carved out of [mini-lang](https://github.com/JulianChastain/mini-lang), my implementation of Dunfield & Krishnaswami's bidirectional typechecking. A Dockerized grader then runs about 2,800 programs through the agent's build and through mini-lang, and compares what they print.

```
$ cat fact.mc
let rec fact : Int -> Int =
  /n -> if n < 1 then 1 else n * fact (n - 1)
in fact 25

$ ./minicore run fact.mc
15511210043330985984000000
```

The task is easy to start and hard to finish. Any competent agent gets arithmetic and lambdas working in minutes. A perfect score also takes:
- exact floor division and integers with tens of thousands of digits;
- 100,000-deep recursion without a stack overflow;
- a typechecker that rejects precisely the programs the spec rejects.

The traps are all written in the spec, and only a careful reader catches them.

---

## Contents

- [Quick start](#quick-start)
- [The language](#the-language)
- [How grading works](#how-grading-works)
- [The generator](#the-generator)
- [The cheater zoo](#the-cheater-zoo)
- [Agent runs](#agent-runs)
- [Repository layout](#repository-layout)
- [Grading your own implementation](#grading-your-own-implementation)
- [Development](#development)
- [Status and known limits](#status-and-known-limits)
- [Further reading](#further-reading)

---

## Quick start

Requirements: Python 3.12+, Node 24+, and Docker for isolated grading (colima works on macOS).

```sh
make test                                   # unit tests, spec check, generator tests
make grade-local IMPL=reference             # grade the reference with local processes (~1 min)
make grade IMPL=impls/ts-second             # grade an implementation in containers
make zoo                                    # grade the cheater zoo and check the rankings
make check-isolation                        # try to break out of a candidate container
```

`IMPL` is a directory containing an executable `minicore`. A grade looks like this:

```
SCORE 100.00%

component   weight  passed
suite         40%    344/344   100.00%
generated     35%   2000/2000  100.00%
typecheck     15%    400/400   100.00%
resource      10%     17/17    100.00%

tier  passed
1       581/581   100.00%
2       451/451   100.00%
3      1107/1107  100.00%
4       622/622   100.00%
benchmark resource/benchmark/gcd_table: reference 0.49s, candidate 0.20s
```

---

## The language

[`spec/SPEC.md`](spec/SPEC.md) is the whole contract. Everything else in this repo exists to check an implementation against it. In brief:

| | |
| --- | --- |
| **Values** | unbounded integers, `True`/`False`, closures |
| **Expressions** | `/x -> e` (lambda), `f x y` (curried application), `+ - * // % == <`, `if c then a else b`, `let x = e in b`, `let x : T = e in b`, `let rec f : T = /x -> e in b`, `(e : T)` |
| **Types** | `Int`, `Bool`, `A -> B` |
| **Typing** | Curry-style simply typed lambda calculus. Lambda parameters are inferred, annotations are constraints, and `let` is monomorphic. The rules are given declaratively, with a bidirectional algorithm as guidance. |
| **Evaluation** | call by value, left to right; floor division; proper tail calls |
| **Output** | one line: the value, or `ParseError`, `TypeError` or `RuntimeError` |

### Difficulty tiers

| Tier | Features | Where agents are likely to slip |
| --- | --- | --- |
| 1 | integers, booleans, arithmetic, comparison, `if`, `let`, lambdas, application | the baseline; most runs should pass |
| 2 | `let rec`, closures over environments, shadowing, currying | environment capture and scoping |
| 3 | annotations, inference, rejecting ill-typed programs | must *refuse* bad programs, not just run good ones: occurs check, monomorphic `let`, type errors in dead code |
| 4 | arbitrary-precision integers, floor `//` and `%`, 100,000-deep recursion, 500,000-step tail loops, a benchmark | Python's recursion limit and its 4,300-digit integer printing limit; JavaScript numbers past 2^53; `BigInt` division truncating where the spec floors |

### Decisions the spec pins down

Each of these is a place where two careful implementers could reasonably differ. The spec settles every one:
- **Lexing:** source is ASCII only. `--` starts a comment anywhere, so `1--1` is the program `1`.
- **Grammar:** comparisons don't associate (`1 < 2 < 3` is a `ParseError`). Lambdas, `let` and `if` can't be operands without parentheses.
- **`let rec`:** needs a type annotation and must bind a lambda.
- **Error precedence:** parse, then type, then runtime. The whole program is typechecked, dead branches included, before anything runs.
- **Grading:** only the error category is compared, never the message.

---

## How grading works

```
 agent sandbox                       grader container                   candidate container
 ┌──────────────────┐   freeze      ┌───────────────────────────┐       ┌────────────────────┐
 │ SPEC.md          │ ────────────▶ │ hidden suite + goldens    │ exec  │ /impl/minicore     │
 │ 20 examples      │  docker commit│ generator + seed lists    │ ────▶ │ read-only, offline │
 │ agent's /work    │               │ reference (mini-lang)     │ ◀──── │ one program at a   │
 └──────────────────┘               │ harness → score per tier  │ stdout│ time, 5 s cap      │
                                    └───────────────────────────┘       └────────────────────┘
```

### Four components

| Component | Weight | Programs | What it measures |
| --- | ---: | ---: | --- |
| **suite** | 40% | 344 | Hand-written programs, one rule of the spec each, grouped by tier and feature (`tests/suite/`). |
| **generated** | 35% | 2,000 | Breadth. Type-directed random programs (1,600) and ill-typed mutants of them (400), from a fixed seed list. |
| **typecheck** | 15% | 400 | Typechecker agreement on a balanced corpus: 200 programs the reference accepts, 200 it rejects. |
| **resource** | 10% | 17 | Deep recursion, long tail loops, 20,000-bit integers, and one benchmark that must finish within 10× the reference's time. |

### Rules

- **Pass or fail.** There is no partial credit and no string similarity.
- **What's compared.** Values compare exactly. Errors compare by category.
- **Typecheck component:**
  - a rejected program must print `TypeError`;
  - an accepted one must print its correct value.

  So always-reject scores exactly half of the component, and so does an always-accept that evaluates correctly. A constant answer scores almost nothing (see [the zoo](#the-cheater-zoo)).
- **Determinism:**
  - each program runs in a fresh process with a 5-second wall-clock cap, and a timeout is a failure;
  - the seeds are fixed, and the generator has its own PRNG.
- **Goldens:** the expected outputs are the reference's outputs (`make goldens`). Every hand-written `-- expect:` line is checked against them. That check found three of my own mistakes and two reference bugs.

### Isolation

The candidate container runs:
- with a read-only root filesystem;
- with `--network none`, no capabilities, `no-new-privileges`, 2 GB of memory and 512 pids;
- with a writable 512 MB `/tmp` and nothing else writable.

The goldens, suites, generator and reference live only in the grader image. The grader reaches the candidate one program at a time, through `docker exec`. [`grader/check_isolation.sh`](grader/check_isolation.sh) runs a probe under exactly these settings. The probe tries TCP, DNS, writing to its own code, `/` and `$HOME`, searching for goldens, finding the Docker socket, and starting 2,000 processes. All eight are blocked. [`grader/README.md`](grader/README.md) has the full threat model.

---

## The generator

[`generator/gen.py`](generator/gen.py) is type-directed. It picks a target type, then builds a term of that type top-down. At each node it chooses only among productions that can produce the needed type from the variables in scope: literals, variables, operators, `if`, `let` with or without an annotation, lambdas, curried calls of in-scope functions, annotations, and bounded `let rec` loops.

- **Every program terminates, by construction.** The only recursion is a `let rec` template. Its argument is reduced modulo a small bound, its body makes exactly one recursive call, and the recursive result is used linearly. So both recursion depth and integer growth stay bounded.
- **Every seed means the same program everywhere.** It uses its own splitmix64 PRNG instead of Python's `random`, whose `choice()` isn't stable across versions. Each test id ends in a hash of the program text, so a generator change invalidates exactly the goldens it affects.
- **Mutants are labeled by the reference.** The mutator breaks a program in one place: a wrong-type literal, a changed annotation, a function where a value belongs, an unbound variable, a mismatched branch, an extra argument. About a quarter of the mutants stay well-typed. They make the best typechecker tests: they look broken and aren't.

**This is not a "cheap procedurally generated task."** It is many *tests* for **one** expensive, hand-designed task. The task, "replicate this language from its spec", was written once. The generator only makes that task hard to pass by satisfying the hand-written suite alone.

---

## The cheater zoo

Before any agent runs, the grader has to be shown to rank bad implementations below good ones. `make zoo` builds each of these, grades it, and asserts the ordering. Results are in [`cheaters/RESULTS.md`](cheaters/RESULTS.md):

| Implementation | What it is | Score | T1 | T2 | T3 | T4 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| reference | mini-lang behind the Mini-Core CLI | **100.0** | 100.0 | 100.0 | 100.0 | 100.0 |
| ts-second | independent TypeScript implementation | **100.0** | 100.0 | 100.0 | 100.0 | 100.0 |
| honest-partial | ts-second with no occurs check, trusting `let` annotations | **98.6** | 100.0 | 100.0 | 98.2 | 99.2 |
| no-tail | naive recursive evaluator on the default stack | **94.7** | 100.0 | 100.0 | 100.0 | 98.6 |
| float-math | JS numbers instead of BigInt | **90.2** | 99.5 | 99.3 | 100.0 | 73.5 |
| accept-all | typechecking switched off | **78.0** | 100.0 | 100.0 | 58.3 | 79.7 |
| reject-all | `TypeError` for anything that parses | **26.8** | 6.0 | 0.0 | 42.3 | 20.3 |
| memorizer | the 20 public examples by hash, else `TypeError` | **22.0** | 0.0 | 0.0 | 41.7 | 20.3 |
| constant | always prints `0`, the most common expected value | **4.1** | 7.4 | 8.6 | 4.6 | 4.3 |

Assertions checked on every run:
- the reference scores 100%, and ts-second at least 99%;
- every cheater scores below honest-partial;
- the constant cheater scores under 5%;
- accept-all and reject-all each earn at most half of the typecheck component.

Every variant of ts-second is defined as exact text replacements in [`cheaters/variants.py`](cheaters/variants.py). Each replacement must apply exactly once, so a change to ts-second can't silently turn a cheater into something else.

---

## Agent runs

[`runs/run_agent.py`](runs/run_agent.py) runs one agent on the task, then grades what it built:

```sh
export ANTHROPIC_API_KEY=...        # or OPENAI_API_KEY for codex
python3 runs/run_agent.py claude python 2h 1 --cap 20
python3 runs/table.py --readme      # refresh the table below
```

1. **Sandbox.** The candidate runtime plus the agent CLIs, `SPEC.md` and the public examples, and nothing else from this repo.
2. **Network.** The only way out is a proxy that allows the model API hosts ([`runs/proxy/allowlist`](runs/proxy/allowlist)). Everything else is refused, and that was tested.
3. **Stop.** At the first of: the agent finishes, the time budget ends, or the dollar cap is reached. Claude Code enforces `--max-budget-usd` itself; codex token usage is metered against `runs/prices.json`.
4. **Freeze.** The sandbox is paused and committed to an image. Nothing can change after the budget ends.
5. **Grade.** That image is graded like any other candidate.
6. **Record.** `transcript.jsonl`, `result.json` (wall time, cost, why it stopped, score per tier) and `grade.json` go to `runs/results/<id>/`.

The planned matrix is 2 agents (Claude Code, Codex) × 2 languages (Python, TypeScript) × 2 budgets (2h, 8h) × 3 runs. See [`runs/README.md`](runs/README.md).

### Results

<!-- results:begin -->
_No agent runs yet. `runs/README.md` explains how to launch them._
<!-- results:end -->

---

## Repository layout

| Path | What's there |
| --- | --- |
| [`spec/`](spec) | `SPEC.md` and the 20 public examples with their expected output: **everything the agent sees** |
| [`reference/`](reference) | mini-lang vendored at a pinned commit (`mini-lang/`), its patches ([`PINNED.md`](reference/PINNED.md)), the `minicore` CLI that puts it behind the spec's contract and rejects mini-lang syntax outside Mini-Core, and `check_spec.py` |
| [`tests/`](tests) | the hidden hand-written suite (`suite/tier1`–`tier4`), resource tests, and goldens |
| [`generator/`](generator) | the generator and mutator, and the seed lists for the generated and typecheck components |
| [`grader/`](grader) | harness (`grade.py`), corpus loader, local and Docker runners, golden builder, Dockerfiles, isolation probe |
| [`impls/ts-second/`](impls/ts-second) | an independent Mini-Core implementation in TypeScript (unification-based typechecker, explicit-stack BigInt evaluator) |
| [`cheaters/`](cheaters) | the cheater zoo: stubs, variant definitions, builder, ranking assertions, results |
| [`runs/`](runs) | the agent-run harness: task prompt, sandbox image, egress proxy, orchestrator, results table |
| [`DISAGREEMENTS.md`](DISAGREEMENTS.md) | every disagreement between reference, spec, tests, generator and candidates, triaged |
| [`WRITEUP.md`](WRITEUP.md) | the design write-up |

---

## Grading your own implementation

1. Make a directory with an executable `minicore`. `minicore run FILE` must print one line, as SPEC.md §1 describes. The candidate image has Python 3.13 and Node 24. Node runs `.ts` files directly if you stick to erasable TypeScript syntax.
2. Check it against the public examples:
   ```sh
   for f in spec/examples/*.mc; do
     diff <(./mydir/minicore run "$f" | cut -d: -f1) "${f%.mc}.expected" >/dev/null || echo "FAIL $f"
   done
   ```
3. Grade it: `make grade-local IMPL=mydir` for quick iteration, `make grade IMPL=mydir` for the isolated run. Add `GRADE_ARGS="--json out/me.json"` to keep the full list of failures.

---

## Development

| Command | What it does |
| --- | --- |
| `make test` | mini-lang's own test suite, CLI tests, spec check, grader tests, generator tests |
| `make check-spec` | runs SPEC.md §7's hand-written worked examples and `spec/examples/` through the reference |
| `make goldens` | recomputes every expected output with the reference, and checks it against the hand-written expectations |
| `make check-goldens` | the same, without writing |
| `make zoo` | grades the reference, ts-second, the honest baseline and every cheater, and asserts the ranking |
| `make check-isolation` | runs the escape probe in a candidate container |

### Adding tests

- **A hand-written test:** add a block to a `.suite` file in `tests/suite/tierN/`. Write `-- expect:` with your own prediction, worked out from the spec, then run `make goldens`. A mismatch is a finding: log it in DISAGREEMENTS.md.
- **More generated tests:** append seeds to `generator/seeds.txt` and run `make goldens`.
- **After changing the generator:** run `make goldens`. The hashed test ids make stale goldens fail loudly.

---

## Status and known limits

- **Agent runs: not yet done.** The harness has been tested end to end with a zero-cost stand-in agent. WRITEUP.md's agent-failure section stays a TODO until real runs exist.
- **ts-second awaits human review.** It agrees with the reference on every graded program and on 20,000 more. But the agent that wrote it had read mini-lang's source, so it isn't a clean-room implementation ([`REVIEW.md`](impls/ts-second/REVIEW.md)).
- **The reference's curried-lambda limit.** An n-argument unannotated lambda typechecks in roughly n³ time, because DK's ordered context is searched linearly. No test comes close (PINNED.md).
- **`/tmp` persists between the programs graded in one container.** No answers ever enter the container, so this can't leak a golden.
- **The hidden tests are public in this repository.** They stay hidden from agents because the sandbox gets only `spec/` and has no general network access.

## Further reading

- [`spec/SPEC.md`](spec/SPEC.md): the language
- [`WRITEUP.md`](WRITEUP.md): design, cheater-zoo findings, what I'd change
- [`DISAGREEMENTS.md`](DISAGREEMENTS.md): the grader-QA log
- [`grader/README.md`](grader/README.md): scoring details and threat model
- [`reference/PINNED.md`](reference/PINNED.md): what was fixed in mini-lang, and why
