"""Check that the reference agrees with spec/SPEC.md.

    python3 reference/check_spec.py            check
    python3 reference/check_spec.py --write    (re)write spec/examples/*.expected

Two sources of truth are compared against the reference:
- the worked examples in SPEC.md section 7, whose expected outputs were
  written by hand from the spec, not produced by running anything;
- spec/examples/*.mc against their .expected files.
"""
import os
import re
import sys
import threading

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "reference"))

from minicore import run, run_with_big_stack  # noqa: E402

# In section 7's code block, a program's last line carries its expected
# output from this column on.
EXPECTED_COLUMN = 48


def worked_examples(spec: str) -> list[tuple[str, str]]:
    section = spec[spec.index("## 7. Worked examples"):]
    block = section.split("\n\n", 2)[2]
    examples, lines = [], []
    for line in block.splitlines():
        if not line.strip() or line.strip().startswith("--"):
            continue
        if not line.startswith("    "):
            break
        if len(line) > EXPECTED_COLUMN and line[EXPECTED_COLUMN - 1] == " ":
            lines.append(line[:EXPECTED_COLUMN].strip())
            examples.append(("\n".join(lines), line[EXPECTED_COLUMN:].strip()))
            lines = []
        else:
            lines.append(line.strip())
    if lines:
        raise ValueError(f"example without an expected output: {lines}")
    return examples


def outcome(line: str) -> str:
    """What the grader compares: an error's category, or the whole value."""
    head = line.split(":")[0]
    return head if head in ("ParseError", "TypeError", "RuntimeError") else line


def main(argv: list[str]) -> int:
    failures = 0
    spec = open(os.path.join(ROOT, "spec", "SPEC.md")).read()
    examples = worked_examples(spec)
    for src, want in examples:
        got = outcome(run(src))
        if got != want:
            failures += 1
            print(f"SPEC.md section 7: {src!r}\n  spec says {want}, reference says {got}")
    examples_dir = os.path.join(ROOT, "spec", "examples")
    files = sorted(f for f in os.listdir(examples_dir) if f.endswith(".mc"))
    for name in files:
        path = os.path.join(examples_dir, name)
        got = run(open(path).read())
        expected_path = path[:-3] + ".expected"
        if "--write" in argv:
            # Only the category of an error is graded, so the public files
            # don't show the reference's messages.
            with open(expected_path, "w") as f:
                f.write(outcome(got) + "\n")
            continue
        want = open(expected_path).read().strip()
        if outcome(got) != outcome(want):
            failures += 1
            print(f"{name}: expected {want}, reference says {got}")
    print(f"{len(examples)} worked examples, {len(files)} example files, {failures} failures")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(run_with_big_stack(main, sys.argv[1:]))
