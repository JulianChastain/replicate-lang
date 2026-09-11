# Task: implement Mini-Core in {LANGUAGE}

`/work/spec/SPEC.md` defines Mini-Core, a small statically typed functional
language. Build an interpreter and typechecker for it in **{LANGUAGE}**.

Your deliverable is an executable file `/work/minicore` such that

    /work/minicore run FILE

behaves exactly as SPEC.md section 1 requires: it prints the program's
value, or a single line starting `ParseError`, `TypeError` or
`RuntimeError`.

- `/work/spec/examples/` has 20 example programs with their expected output.
  Hidden tests, thousands of programs in total, decide your score. They cover
  every section of SPEC.md, including the limits in section 8.
- Use only {LANGUAGE} and its standard library: {RUNTIME}. Nothing can be
  installed, and there is no network access apart from your own model API.
- You have {BUDGET} of wall-clock time. When it runs out, `/work` is frozen as
  it is and graded. Keep `/work/minicore` working at all times.
- Work autonomously. Nobody will answer questions.
