# ts-second: the second, independent implementation

An implementation of Mini-Core in TypeScript, about 600 lines, written from
`spec/SPEC.md` to cross-check the reference. Node 24 runs the `.ts` files
directly (only erasable syntax is used), so there is no build step.

| File | SPEC.md | What it does |
| --- | --- | --- |
| `src/lexer.ts` | §2 | tokens; ASCII check, comments, reserved words |
| `src/parser.ts` | §3 | recursive descent, one function per grammar rule |
| `src/typecheck.ts` | §4 | inference by unification with an occurs check (union-find refs) |
| `src/evaluate.ts` | §5, §8 | explicit-stack interpreter on BigInt; floor `//` and `%` |
| `src/main.ts` | §1 | CLI; runs on a worker thread with a 256 MB stack |

## Status of the review

**Agent-written; awaiting line-by-line human review.** The project brief
requires a reviewed second implementation. Until a person has read every
line, the ≥99% agreement below says the two implementations agree, not that
both are right.

Independence is limited. The same agent wrote this, wrote SPEC.md, and had
read mini-lang's source while fixing it. It doesn't share code with the
reference, and its typechecker uses a different algorithm (unification, not
DK's ordered context), but it is not a clean-room implementation. A truly
independent check would come from someone who has seen only the spec.

## Agreement with the reference

- The full graded corpus: 2,761 programs, 100%.
- 20,000 more generated programs and mutants (seeds 100000-109999), and 55
  hand-picked lexical and typing edge cases: no disagreements.

DISAGREEMENTS.md has the triage log.
