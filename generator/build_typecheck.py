"""Choose the typechecker-agreement corpus and write typecheck_seeds.txt.

    python3 generator/build_typecheck.py

The corpus is balanced: 200 programs the reference accepts and 200 it
rejects with a TypeError, so answering "accept" or "reject" to everything
scores exactly half. Accepted programs come half from ordinary generated
programs and half from mutants that turned out well-typed anyway (near
misses, which test that a checker isn't too strict). Programs that end in
a RuntimeError or ParseError are left out, so the label is purely about
typing. Seeds come from a range disjoint from seeds.txt.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "reference")]

import gen  # noqa: E402
from minicore import run, run_with_big_stack  # noqa: E402

PER_SIDE = 200
OUT = os.path.join(HERE, "typecheck_seeds.txt")


def category(src: str) -> str:
    head = run(src).split(":")[0]
    return head if head in ("ParseError", "TypeError", "RuntimeError") else "value"


def main(argv) -> int:
    rng = gen.Rng(20260901)
    used = {seed for _, seed in gen.seed_list()}
    accept_plain, accept_near, reject = [], [], []
    while len(accept_plain) < PER_SIDE // 2 or len(accept_near) < PER_SIDE // 2 or len(reject) < PER_SIDE:
        seed = rng.next() & 0xFFFFFFFF
        if seed in used:
            continue
        used.add(seed)
        if len(accept_plain) < PER_SIDE // 2 and category(gen.program(seed)) == "value":
            accept_plain.append(("program", seed))
        m = category(gen.mutant(seed))
        if m == "value" and len(accept_near) < PER_SIDE // 2:
            accept_near.append(("mutant", seed))
        elif m == "TypeError" and len(reject) < PER_SIDE:
            reject.append(("mutant", seed))
    chosen = accept_plain + accept_near + reject
    chosen.sort(key=lambda ks: gen.Rng(ks[1]).next())  # interleave
    with open(OUT, "w") as f:
        f.write("# The typecheck component: 200 accepted, 200 rejected (generator/build_typecheck.py).\n")
        for kind, seed in chosen:
            f.write(f"{kind} {seed}\n")
    print(f"wrote {len(chosen)} seeds to {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(run_with_big_stack(main, sys.argv[1:]))
