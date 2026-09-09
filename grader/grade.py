"""Grade a Mini-Core implementation.

    python3 grader/grade.py IMPL [--json FILE] [--jobs N] [--component C]...

IMPL is an executable that implements `IMPL run FILE` (SPEC.md section 1).
Every program runs in a fresh process with a 5 s wall-clock limit. Each
test passes or fails; there is no partial credit. The score is the
weighted sum of the four components' pass rates (corpus.COMPONENTS).
"""
import argparse
import json
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from corpus import COMPONENTS, ROOT, all_tests, load_goldens, outcome  # noqa: E402
from runner import DockerRunner, LocalRunner, Result, run_all  # noqa: E402


def passes(component: str, golden: str, result: Result) -> bool:
    if result.status != "ok":
        return False
    got = outcome(result.line)
    if component == "typecheck" and golden == "TypeError":
        return got == "TypeError"
    # Everywhere else, including a well-typed program in the typecheck
    # component: an "accept" counts only if the program then runs to the
    # right answer. Otherwise a constant stub would earn half of the
    # typecheck component by never printing TypeError.
    return got == golden


REFERENCE = os.path.join(ROOT, "reference", "minicore")


def reference_times(tests) -> dict[str, float]:
    """The reference's best-of-3 time on each benchmark, measured here."""
    runner = LocalRunner(REFERENCE, timeout=60)
    return {t.id: min(runner.run(t.source).seconds for _ in range(3))
            for t in tests if t.time_factor}


def score(tests, goldens, results, ref_times=None) -> dict:
    """Pass counts per component and tier, and the weighted total."""
    counts = defaultdict(lambda: [0, 0])  # (component, tier) -> [passed, total]
    failures = []
    for t in tests:
        golden = goldens[t.id]
        ok = passes(t.component, golden, results[t.id])
        if ok and t.time_factor:
            limit = t.time_factor * ref_times[t.id]
            if results[t.id].seconds > limit:
                ok = False
                results[t.id] = Result("too slow", results[t.id].line, "", results[t.id].seconds)
        c = counts[(t.component, t.tier)]
        c[0] += ok
        c[1] += 1
        if not ok:
            r = results[t.id]
            failures.append({"id": t.id, "expected": golden, "got": r.line, "status": r.status})
    components = {}
    for comp in COMPONENTS:
        passed = sum(v[0] for (c, _), v in counts.items() if c == comp)
        total = sum(v[1] for (c, _), v in counts.items() if c == comp)
        if total:
            components[comp] = {"passed": passed, "total": total, "rate": passed / total}
    # Components without tests yet are left out, and the weights of the
    # rest scaled up to sum to 1.
    weight = sum(COMPONENTS[c] for c in components)
    total_score = sum(COMPONENTS[c] * v["rate"] for c, v in components.items()) / weight
    tiers = defaultdict(lambda: [0, 0])
    for (_, tier), v in counts.items():
        tiers[tier][0] += v[0]
        tiers[tier][1] += v[1]
    return {
        "score": total_score,
        "components": components,
        "tiers": {str(t): {"passed": p, "total": n, "rate": p / n} for t, (p, n) in sorted(tiers.items())},
        "cells": {f"{c}/tier{t}": {"passed": p, "total": n} for (c, t), (p, n) in sorted(counts.items())},
        "failures": failures,
    }


def report(s: dict, max_failures: int = 15) -> str:
    lines = [f"SCORE {100 * s['score']:.2f}%", "", "component   weight  passed"]
    for comp, v in s["components"].items():
        lines.append(f"{comp:<11} {COMPONENTS[comp]:>5.0%}  {v['passed']:>5}/{v['total']:<5} {100 * v['rate']:6.2f}%")
    lines += ["", "tier  passed"]
    for tier, v in s["tiers"].items():
        lines.append(f"{tier:<5} {v['passed']:>5}/{v['total']:<5} {100 * v['rate']:6.2f}%")
    for tid, b in s.get("benchmarks", {}).items():
        lines.append(f"benchmark {tid}: reference {b['reference_s']:.2f}s, candidate {b['candidate_s']:.2f}s")
    if s["failures"]:
        lines += ["", f"{len(s['failures'])} failures" + (f" (first {max_failures})" if len(s["failures"]) > max_failures else "")]
        for f in s["failures"][:max_failures]:
            got = f["got"] if f["status"] == "ok" else f"<{f['status']}>"
            lines.append(f"  {f['id']}: expected {f['expected'][:60]!r}, got {got[:60]!r}")
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("impl", nargs="?", help="the minicore executable, or its directory")
    ap.add_argument("--container", help="grade by `docker exec` in this running container instead")
    ap.add_argument("--cmd", default="/impl/minicore", help="the candidate's path inside --container")
    ap.add_argument("--json", help="also write the full results here")
    ap.add_argument("--jobs", type=int)
    ap.add_argument("--component", action="append", choices=list(COMPONENTS))
    args = ap.parse_args(argv)
    goldens = load_goldens()
    tests = [t for t in all_tests() if not args.component or t.component in args.component]
    missing = [t.id for t in tests if t.id not in goldens]
    if missing:
        print(f"{len(missing)} tests have no golden; run `make goldens` ({missing[0]}, ...)", file=sys.stderr)
        return 2

    def progress(i, n):
        if sys.stderr.isatty():
            print(f"\r{i}/{n}", end="", file=sys.stderr, flush=True)

    if args.container:
        runner = DockerRunner(args.container, args.cmd)
    elif args.impl:
        runner = LocalRunner(args.impl)
    else:
        ap.error("give IMPL or --container")
    results = run_all(runner, tests, args.jobs, progress)
    if sys.stderr.isatty():
        print(file=sys.stderr)
    # Measured after the candidate's runs, not alongside them.
    ref_times = reference_times(tests)
    s = score(tests, goldens, results, ref_times)
    s["benchmarks"] = {tid: {"reference_s": ref_times[tid], "candidate_s": results[tid].seconds}
                       for tid in ref_times}
    print(report(s))
    if args.json:
        s["impl"] = args.impl or f"{args.container}:{args.cmd}"
        with open(args.json, "w") as f:
            json.dump(s, f, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
