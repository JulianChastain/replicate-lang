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
GOLDENS_DIR = os.path.join(ROOT, "tests", "goldens")

# The four graded components and their weights in the final score.
COMPONENTS = {"suite": 0.40, "generated": 0.35, "typecheck": 0.15, "resource": 0.10}

ERROR_CATEGORIES = ("ParseError", "TypeError", "RuntimeError")

# The whole line, its line break included.
_EXPECT = re.compile(r"^-- expect: ([^\r\n]*)(?:\r?\n|$)", re.M)


@dataclass(frozen=True)
class Test:
    id: str  # unique, e.g. suite/tier2/closures/compose
    component: str  # a key of COMPONENTS
    tier: int
    source: str
    # What the test's author expected, if they wrote it down. The golden
    # (the reference's answer) is what's graded; this is for checking it.
    hand_expected: str | None = None


def outcome(line: str) -> str:
    """What's compared: an error's category, or the whole printed value."""
    line = line.strip()
    head = line.split(":", 1)[0]
    return head if head in ERROR_CATEGORIES else line


def parse_suite(text: str) -> list[tuple[str, str, str | None]]:
    """(name, source, hand_expected) for each `=== name` block."""
    blocks = re.split(r"^=== (\S+)\r?\n", text, flags=re.M)
    if blocks[0].strip():
        raise ValueError("text before the first === header")
    out = []
    for name, body in zip(blocks[1::2], blocks[2::2]):
        m = _EXPECT.search(body)
        expected = m.group(1).strip() if m else None
        source = _EXPECT.sub("", body, count=1)
        out.append((name, source, expected))
    return out


def suite_tests() -> list[Test]:
    tests = []
    for tier_dir in sorted(os.listdir(SUITE_DIR)):
        tier = int(tier_dir.removeprefix("tier"))
        for fname in sorted(os.listdir(os.path.join(SUITE_DIR, tier_dir))):
            if not fname.endswith(".suite"):
                continue
            feature = fname.removesuffix(".suite")
            with open(os.path.join(SUITE_DIR, tier_dir, fname), encoding="utf-8", newline="") as f:
                text = f.read()
            for name, source, expected in parse_suite(text):
                tests.append(Test(f"suite/{tier_dir}/{feature}/{name}", "suite", tier, source, expected))
    ids = [t.id for t in tests]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate test names in the suite")
    return tests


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
    return suite_tests() + generated_tests() + typecheck_tests()


def load_goldens() -> dict[str, str]:
    goldens = {}
    if os.path.isdir(GOLDENS_DIR):
        for fname in sorted(os.listdir(GOLDENS_DIR)):
            if fname.endswith(".json"):
                with open(os.path.join(GOLDENS_DIR, fname)) as f:
                    goldens.update(json.load(f))
    return goldens
