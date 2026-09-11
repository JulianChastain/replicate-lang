"""Build the README's results table from runs/results/*/result.json.

    python3 runs/table.py            print the table
    python3 runs/table.py --readme   also replace it in README.md

One row per agent, language and budget: the mean score over its runs,
each run's score, mean per-tier pass rates, wall time and cost. Short
smoke runs show up as their own budget (e.g. 10m).
"""
import glob
import json
import os
import re
import sys
from collections import defaultdict
from statistics import mean

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BEGIN, END = "<!-- results:begin -->", "<!-- results:end -->"


def load():
    runs = []
    for path in sorted(glob.glob(os.path.join(HERE, "results", "*", "result.json"))):
        with open(path) as f:
            runs.append(json.load(f))
    return runs


def pct(x):
    return "–" if x is None else f"{100 * x:.1f}"


def table(runs) -> str:
    if not runs:
        return "_No agent runs yet. `runs/README.md` explains how to launch them._"
    groups = defaultdict(list)
    for r in runs:
        groups[(r["agent"], r.get("model") or "default", r["language"], r["budget"])].append(r)
    lines = [
        "| Agent | Model | Language | Budget | Runs | Mean score | Run scores | T1 | T2 | T3 | T4 | Mean wall | Mean cost |",
        "| --- | --- | --- | --- | ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for (agent, model, lang, budget), rs in sorted(groups.items()):
        scores = [r["score"] or 0.0 for r in rs]
        tiers = []
        for t in ("1", "2", "3", "4"):
            vals = [(r["tiers"] or {}).get(t, {}).get("rate", 0.0) for r in rs]
            tiers.append(pct(mean(vals)))
        lines.append(
            f"| {agent} | {model} | {lang} | {budget} | {len(rs)} | **{pct(mean(scores))}** | "
            f"{', '.join(pct(s) for s in scores)} | {' | '.join(tiers)} | "
            f"{mean(r['wall_s'] for r in rs) / 60:.0f} min | ${mean(r['cost_usd'] for r in rs):.2f} |"
        )
    return "\n".join(lines)


def main(argv) -> int:
    t = table(load())
    print(t)
    if "--readme" in argv:
        path = os.path.join(ROOT, "README.md")
        s = open(path).read()
        if BEGIN not in s:
            raise SystemExit("README.md has no results markers")
        s = re.sub(re.escape(BEGIN) + ".*?" + re.escape(END), f"{BEGIN}\n{t}\n{END}", s, flags=re.S)
        with open(path, "w") as f:
            f.write(s)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
