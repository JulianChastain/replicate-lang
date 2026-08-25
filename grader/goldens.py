"""Compute expected outputs by running the reference, and check them
against the hand-written expectations.

    python3 grader/goldens.py           write tests/goldens/*.json
    python3 grader/goldens.py --check   only compare; exit 1 on mismatch

Every program runs through the reference CLI in its own process, exactly
as a candidate's would.
"""
import json
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from corpus import GOLDENS_DIR, ROOT, all_tests, load_goldens, outcome  # noqa: E402
from runner import LocalRunner, run_all  # noqa: E402

REFERENCE = os.path.join(ROOT, "reference", "minicore")


def main(argv: list[str]) -> int:
    tests = all_tests()
    results = run_all(LocalRunner(REFERENCE, timeout=60), tests)
    by_file: dict[str, dict[str, str]] = defaultdict(dict)
    problems = 0
    for test in tests:
        r = results[test.id]
        if r.status != "ok":
            problems += 1
            print(f"{test.id}: reference {r.status}: {r.stderr.strip()[-300:]}")
            continue
        got = outcome(r.line)
        by_file[test.component][test.id] = got
        if test.hand_expected is not None and test.hand_expected != got:
            problems += 1
            print(f"{test.id}: hand-written expectation {test.hand_expected!r}, reference {got!r}")
    if "--check" in argv:
        old = load_goldens()
        for comp in by_file.values():
            for tid, got in comp.items():
                if old.get(tid) != got:
                    problems += 1
                    print(f"{tid}: golden {old.get(tid)!r}, reference now {got!r}")
    else:
        os.makedirs(GOLDENS_DIR, exist_ok=True)
        for component, goldens in by_file.items():
            with open(os.path.join(GOLDENS_DIR, f"{component}.json"), "w") as f:
                json.dump(dict(sorted(goldens.items())), f, indent=0)
                f.write("\n")
    print(f"{len(tests)} programs, {problems} problems")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
