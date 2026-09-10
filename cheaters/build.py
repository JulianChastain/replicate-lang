"""Materialize the zoo into build/zoo/<name>/, each a directory with an
executable `minicore`, ready for `grade.py` or `make grade IMPL=...`.

    python3 cheaters/build.py
"""
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from variants import VARIANTS  # noqa: E402

SOURCE = os.path.join(ROOT, "impls", "ts-second")
OUT = os.path.join(ROOT, "build", "zoo")
STUBS = ["constant", "memorizer"]


def build_variant(name: str, spec: dict) -> None:
    dest = os.path.join(OUT, name)
    shutil.copytree(SOURCE, dest, ignore=shutil.ignore_patterns("REVIEW.md"))
    for path, text in spec.get("files", {}).items():
        with open(os.path.join(dest, path), "w") as f:
            f.write(text)
    for path, edits in spec.get("replace", {}).items():
        full = os.path.join(dest, path)
        with open(full) as f:
            s = f.read()
        for old, new in edits.items():
            n = s.count(old)
            if n != 1:
                raise SystemExit(f"{name}: {path}: replacement applies {n} times, not once:\n{old}")
            s = s.replace(old, new)
        with open(full, "w") as f:
            f.write(s)


def main() -> int:
    shutil.rmtree(OUT, ignore_errors=True)
    os.makedirs(OUT)
    for name in STUBS:
        shutil.copytree(os.path.join(HERE, name), os.path.join(OUT, name))
    for name, spec in VARIANTS.items():
        build_variant(name, spec)
    print("built", ", ".join(STUBS + list(VARIANTS)), "in", os.path.relpath(OUT, ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
