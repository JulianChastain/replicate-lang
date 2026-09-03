"""Every graded program, from every source, as a flat list of Tests.

A Test's `source` is exactly the bytes handed to the candidate; anything
that would give the answer away (the `-- expect:` lines of the hand-written
suite) is removed first.
"""
import hashlib
import json
import os
import re
import sys
from dataclasses import dataclass

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "generator"))

import gen  # noqa: E402
SUITE_DIR = os.path.join(ROOT, "tests", "suite")
RESOURCE_DIR = os.path.join(ROOT, "tests", "resource")
GOLDENS_DIR = os.path.join(ROOT, "tests", "goldens")

# The four graded components and their weights in the final score.
COMPONENTS = {"suite": 0.40, "generated": 0.35, "typecheck": 0.15, "resource": 0.10}

ERROR_CATEGORIES = ("ParseError", "TypeError", "RuntimeError")

# The whole line, its line break included.
_EXPECT = re.compile(r"^-- expect: ([^\r\n]*)(?:\r?\n|$)", re.M)
_DIRECTIVE = re.compile(r"^-- grader: ([^\r\n]*)(?:\r?\n|$)", re.M)


@dataclass(frozen=True)
class Test:
    id: str  # unique, e.g. suite/tier2/closures/compose
    component: str  # a key of COMPONENTS
    tier: int
    source: str
    # What the test's author expected, if they wrote it down. The golden
    # (the reference's answer) is what's graded; this is for checking it.
    hand_expected: str | None = None
    # For benchmarks: the candidate must also finish within this many
    # times the reference's own time on the same program.
    time_factor: float | None = None


def outcome(line: str) -> str:
    """What's compared: an error's category, or the whole printed value."""
    line = line.strip()
    head = line.split(":", 1)[0]
    return head if head in ERROR_CATEGORIES else line


def parse_suite(text: str) -> list[tuple[str, str, str | None, dict]]:
    """(name, source, hand_expected, directives) for each `=== name` block.

    `-- expect: X` gives the author's expected output; `-- grader: KEY VALUE`
    lines are directives such as `benchmark 10`. Both are removed from the
    source the candidate sees."""
    blocks = re.split(r"^=== (\S+)\r?\n", text, flags=re.M)
    if blocks[0].strip():
        raise ValueError("text before the first === header")
    out = []
    for name, body in zip(blocks[1::2], blocks[2::2]):
        m = _EXPECT.search(body)
        expected = m.group(1).strip() if m else None
        source = _EXPECT.sub("", body, count=1)
        directives = {}
        for d in _DIRECTIVE.findall(source):
            key, value = d.split()
            directives[key] = float(value)
        source = _DIRECTIVE.sub("", source)
        out.append((name, source, expected, directives))
    return out


def _suite_files(directory: str, component: str, prefix: str, tier: int) -> list[Test]:
    tests = []
    for fname in sorted(os.listdir(directory)):
        if not fname.endswith(".suite"):
            continue
        feature = fname.removesuffix(".suite")
        with open(os.path.join(directory, fname), encoding="utf-8", newline="") as f:
            text = f.read()
        for name, source, expected, directives in parse_suite(text):
            tests.append(Test(f"{prefix}/{feature}/{name}", component, tier, source, expected,
                              directives.get("benchmark")))
    return tests


def _unique(tests: list[Test]) -> list[Test]:
    ids = [t.id for t in tests]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate test names")
    return tests


def suite_tests() -> list[Test]:
    """The hand-written conformance suite, tests/suite/tier<N>/."""
    tests = []
    for tier_dir in sorted(os.listdir(SUITE_DIR)):
        tier = int(tier_dir.removeprefix("tier"))
        tests += _suite_files(os.path.join(SUITE_DIR, tier_dir), "suite", f"suite/{tier_dir}", tier)
    return _unique(tests)


def resource_tests() -> list[Test]:
    """Deep recursion, long loops, huge integers and the benchmark; all Tier 4."""
    return _unique(_suite_files(RESOURCE_DIR, "resource", "resource", 4))


def _digest(source: str) -> str:
    return hashlib.sha256(source.encode()).hexdigest()[:8]


def generated_tests() -> list[Test]:
    """The differential component: the generator at a fixed list of seeds.

    Each id ends in a hash of the program text, so if the generator ever
    changes what a seed produces, the old golden no longer matches any
    test and grading stops until `make goldens` is rerun.
    """
    return _from_seeds("generated", gen.SEEDS)


def typecheck_tests() -> list[Test]:
    """The typechecker-agreement component: a balanced accept/reject corpus
    chosen by generator/build_typecheck.py. Graded on accept vs. reject
    only (grade.passes)."""
    return _from_seeds("typecheck", gen.TYPECHECK_SEEDS)


def _from_seeds(component: str, path: str) -> list[Test]:
    tests = []
    for kind, seed in gen.seed_list(path):
        source = gen.program(seed) if kind == "program" else gen.mutant(seed)
        tests.append(Test(f"{component}/{kind}-{seed}-{_digest(source)}", component,
                          gen.tier(kind, seed), source))
    return tests


def all_tests() -> list[Test]:
    return suite_tests() + generated_tests() + typecheck_tests() + resource_tests()


def load_goldens() -> dict[str, str]:
    goldens = {}
    if os.path.isdir(GOLDENS_DIR):
        for fname in sorted(os.listdir(GOLDENS_DIR)):
            if fname.endswith(".json"):
                with open(os.path.join(GOLDENS_DIR, fname)) as f:
                    goldens.update(json.load(f))
    return goldens
