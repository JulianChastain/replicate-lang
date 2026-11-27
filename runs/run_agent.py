"""Run one coding agent on the Mini-Core task, then grade what it built.

    python3 runs/run_agent.py AGENT LANG BUDGET RUN --cap USD [--model M]

AGENT is `claude`, `codex` or `spec-agent` (or `selftest`, which needs no key and costs
nothing: it writes a trivial /work/minicore, to test the harness itself), LANG is `python` or `typescript`, BUDGET is a
duration like 2h, 8h or 10m, RUN is the run's number, and --cap is the
run's dollar limit.

The agent works in a container built from runs/Dockerfile.sandbox. The
container holds the spec and the public examples and nothing else from
this repo, and sits on an internal network whose only exit is a proxy
that allows the model APIs. When the time or the money runs out (or the
agent stops), the container is paused and committed to an image at once,
so nothing changes after the budget ends. Then the grader runs on that
image exactly as it would on any other candidate.

Writes runs/results/<id>/: transcript.jsonl (the agent's own event
stream), result.json (time, cost, why it stopped, score per component and
tier) and grade.json (the full grade, failures included).
"""
import argparse
import fcntl
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
NETWORK = "minicore-agents"
PROXY = "minicore-proxy"

LANGUAGES = {
    "python": ("Python", "Python 3.13 (`python3`)"),
    "typescript": ("TypeScript", "Node 24, which runs `.ts` files directly (`node file.ts`; erasable syntax only)"),
}

KEYS = {"claude": "ANTHROPIC_API_KEY", "codex": "OPENAI_API_KEY", "selftest": None, "spec-agent": None}

# spec-agent (github.com/JulianChastain/spec-agent) takes --model
# provider:model-id, so its key depends on the provider.
SPEC_AGENT_KEYS = {"openai": "OPENAI_API_KEY", "anthropic": "ANTHROPIC_API_KEY",
                   "google": "GOOGLE_GENERATIVE_AI_API_KEY", "openrouter": "OPENROUTER_API_KEY", "mock": None}
# spec-agent stops itself this long before the harness freezes the sandbox,
# and at this fraction of --cap, so it ends cleanly; the harness's own time
# limit and cost meter stay the hard stops.
SPEC_AGENT_TIME_MARGIN_S = 120
SPEC_AGENT_CAP_FRACTION = 0.97


def key_name_for(agent: str, model: str | None) -> str | None:
    if agent != "spec-agent":
        return KEYS[agent]
    provider = (model or "").split(":", 1)[0]
    if provider not in SPEC_AGENT_KEYS:
        raise SystemExit(f"spec-agent needs --model provider:model-id, provider one of {sorted(SPEC_AGENT_KEYS)}")
    return SPEC_AGENT_KEYS[provider]

# The selftest "agent": leaves a stub that prints 0, then reports zero cost
# the way Claude Code would.
SELFTEST = ("printf '#!/bin/sh\\necho 0\\n' > /work/minicore && chmod +x /work/minicore && "
            "echo '{\"type\": \"result\", \"total_cost_usd\": 0}'")


def sh(*cmd, check=True, **kw):
    return subprocess.run(cmd, check=check, text=True, capture_output=True, **kw)


def parse_duration(s: str) -> int:
    m = re.fullmatch(r"(\d+)([smh])", s)
    if not m:
        raise SystemExit(f"bad duration {s!r}; use e.g. 2h, 8h, 10m")
    return int(m.group(1)) * {"s": 1, "m": 60, "h": 3600}[m.group(2)]


def build_images(agent: str) -> str:
    """Build the images a run needs; returns the sandbox image's name."""
    sh("docker", "build", "-q", "-t", "minicore-candidate-base", "-f", "grader/Dockerfile.candidate-base", "grader", cwd=ROOT)
    if agent == "spec-agent":
        agent_dir = os.environ.get("SPEC_AGENT_DIR")
        if not agent_dir or not os.path.exists(os.path.join(agent_dir, "dist", "spec-agent.mjs")):
            raise SystemExit("set SPEC_AGENT_DIR to a spec-agent checkout with dist/spec-agent.mjs (`npm run build`)")
        sandbox_image = "minicore-sandbox-spec-agent"
        sh("docker", "build", "-q", "-t", sandbox_image, "--build-context", f"agent={os.path.abspath(agent_dir)}",
           "-f", "runs/spec-agent/Dockerfile", ".", cwd=ROOT)
    else:
        sandbox_image = "minicore-sandbox"
        sh("docker", "build", "-q", "-t", sandbox_image, "-f", "runs/Dockerfile.sandbox", ".", cwd=ROOT)
    sh("docker", "build", "-q", "-t", "minicore-proxy", "runs/proxy", cwd=ROOT)
    return sandbox_image


def proxy_config_current() -> bool:
    """Whether the running proxy enforces exactly the config in runs/proxy/."""
    for name in ("allowlist", "tinyproxy.conf"):
        live = sh("docker", "exec", PROXY, "cat", f"/etc/tinyproxy/{name}", check=False)
        with open(os.path.join(HERE, "proxy", name)) as f:
            if live.returncode != 0 or live.stdout != f.read():
                return False
    return True


def ensure_network():
    if sh("docker", "network", "inspect", NETWORK, check=False).returncode != 0:
        sh("docker", "network", "create", "--internal", NETWORK)
    running = sh("docker", "ps", "-q", "-f", f"name=^{PROXY}$").stdout.strip()
    # A proxy left running from an older build would enforce an older
    # allowlist; replace it when its config differs from runs/proxy/. Compare
    # the files, not the image id: rebuilding an unchanged proxy can give a
    # new id, and replacing the proxy cuts every other run's open API stream.
    if running and not proxy_config_current():
        others = [c for c in sh("docker", "network", "inspect", "-f",
                                "{{range .Containers}}{{.Name}} {{end}}", NETWORK).stdout.split() if c != PROXY]
        if others:
            raise SystemExit(f"the running proxy's config differs from runs/proxy/, but {others} still use it; "
                             "let those runs finish before changing the allowlist")
        running = ""
    if not running:
        sh("docker", "rm", "-f", PROXY, check=False)
        sh("docker", "run", "-d", "--name", PROXY, "minicore-proxy")
        sh("docker", "network", "connect", NETWORK, PROXY)


def agent_command(agent: str, prompt: str, cap: float, model: str | None,
                  budget_s: int = 0, agent_args: list[str] | None = None) -> list[str]:
    if agent == "selftest":
        return ["sh", "-c", SELFTEST]
    if agent == "spec-agent":
        return ["spec-agent", "--model", model, "--workspace", "/work", "--prompt", prompt,
                "--pin", "spec/SPEC.md",
                "--budget-usd", f"{cap * SPEC_AGENT_CAP_FRACTION:.4f}",
                "--time-budget-s", str(max(60, budget_s - SPEC_AGENT_TIME_MARGIN_S)),
                *(agent_args or [])]
    if agent == "claude":
        cmd = ["claude", "-p", prompt, "--output-format", "stream-json", "--verbose",
               "--dangerously-skip-permissions", "--max-budget-usd", str(cap)]
    else:
        cmd = ["codex", "exec", "--json", "--skip-git-repo-check",
               "--dangerously-bypass-approvals-and-sandbox", prompt]
    if model:
        cmd[1:1] = ["--model", model] if agent == "claude" else ["-m", model]
    return cmd


class Meter:
    """Follows the agent's event stream and keeps a running cost.

    Claude Code reports its own total in the final `result` event and
    enforces --max-budget-usd itself. Codex reports token counts per turn,
    which are priced with runs/prices.json; the harness stops the run once
    the total passes the cap. spec-agent prices each model call itself and
    reports it in a `model_call` event, so the running total is known after
    every call, not only at the end.
    """

    def __init__(self, agent: str, prices: dict | None):
        self.agent = agent
        self.prices = prices
        self.cost = 0.0
        self.reported_cost = None

    def feed(self, event: dict):
        if self.agent == "spec-agent":
            if event.get("type") == "model_call":
                self.cost += float(event.get("costUsd", 0))
            elif event.get("type") == "result" and "total_cost_usd" in event:
                self.reported_cost = float(event["total_cost_usd"])
                self.cost = self.reported_cost
            return
        if self.agent in ("claude", "selftest"):
            if event.get("type") == "result" and "total_cost_usd" in event:
                self.reported_cost = float(event["total_cost_usd"])
                self.cost = self.reported_cost
            return
        usage = event.get("usage") or (event.get("msg") or {}).get("usage")
        if usage and self.prices:
            cached = usage.get("cached_input_tokens", 0)
            fresh = usage.get("input_tokens", 0) - cached
            self.cost += (fresh * self.prices["input"] + cached * self.prices["cached_input"]
                          + usage.get("output_tokens", 0) * self.prices["output"]) / 1e6


def load_prices(agent: str, model: str | None) -> dict | None:
    if agent in ("claude", "selftest", "spec-agent"):
        return None
    path = os.path.join(HERE, "prices.json")
    if not os.path.exists(path):
        raise SystemExit("codex runs need runs/prices.json (see prices.example.json) to enforce --cap")
    table = json.load(open(path))
    entry = table.get(model or "")
    if not entry or any(entry.get(k) is None for k in ("input", "cached_input", "output")):
        raise SystemExit(f"runs/prices.json has no complete price for model {model!r}; pass --model and fill it in")
    return entry


def main(argv) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("agent", choices=list(KEYS))
    ap.add_argument("lang", choices=list(LANGUAGES))
    ap.add_argument("budget")
    ap.add_argument("run", type=int)
    ap.add_argument("--cap", type=float, required=True, help="dollar limit for this run")
    ap.add_argument("--model")
    ap.add_argument("--tag", help="added to the run id, e.g. a model name, so runs of one agent with different models don't collide")
    ap.add_argument("--agent-args", default="", help="extra flags for spec-agent, e.g. '--no-compaction'")
    args = ap.parse_args(argv)

    key_name = key_name_for(args.agent, args.model)
    if key_name and not os.environ.get(key_name):
        raise SystemExit(f"set {key_name} for {args.agent} runs")
    budget_s = parse_duration(args.budget)
    prices = load_prices(args.agent, args.model)
    tag = f"-{args.tag}" if args.tag else ""
    run_id = f"{args.agent}{tag}-{args.lang}-{args.budget}-r{args.run}"
    out = os.path.join(HERE, "results", run_id)
    if os.path.exists(out):
        raise SystemExit(f"{out} exists; runs are never overwritten")
    os.makedirs(out)

    sandbox_image = build_images(args.agent)
    ensure_network()
    language, runtime = LANGUAGES[args.lang]
    with open(os.path.join(HERE, "TASK.md")) as f:
        prompt = f.read().format(LANGUAGE=language, RUNTIME=runtime, BUDGET=args.budget)

    sandbox = f"minicore-sandbox-{run_id}"
    proxy_url = f"http://{PROXY}:8888"
    sh("docker", "run", "-d", "--name", sandbox, "--network", NETWORK,
       *(["-e", f"{key_name}={os.environ[key_name]}"] if key_name else []),
       "-e", f"HTTPS_PROXY={proxy_url}", "-e", f"https_proxy={proxy_url}",
       "-e", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1", "-e", "DISABLE_AUTOUPDATER=1",
       "--memory", "4g", "--pids-limit", "1024", "--cpus", "4",
       sandbox_image, "sleep", "infinity")

    meter = Meter(args.agent, prices)
    stop_reason = "agent finished"
    start = time.monotonic()
    command = agent_command(args.agent, prompt, args.cap, args.model, budget_s, shlex.split(args.agent_args))
    proc = subprocess.Popen(["docker", "exec", sandbox] + command,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    stderr_lines: list[str] = []
    threading.Thread(target=lambda: stderr_lines.extend(proc.stderr), daemon=True).start()

    def freeze(reason):
        nonlocal stop_reason
        stop_reason = reason
        # Pausing stops every process in the sandbox at once; nothing can
        # change /work after this.
        sh("docker", "pause", sandbox, check=False)
        # The paused agent will never write again; end the stream we read.
        proc.kill()

    timer = threading.Timer(budget_s, lambda: freeze("time budget"))
    timer.start()
    with open(os.path.join(out, "transcript.jsonl"), "w") as transcript:
        for line in proc.stdout:
            transcript.write(line)
            transcript.flush()
            try:
                meter.feed(json.loads(line))
            except json.JSONDecodeError:
                continue
            if meter.cost > args.cap and stop_reason == "agent finished":
                freeze("dollar cap")
                break
    timer.cancel()
    wall = time.monotonic() - start
    if stop_reason == "agent finished":
        sh("docker", "pause", sandbox, check=False)
    proc.kill()
    image = f"minicore-run:{run_id}"
    sh("docker", "commit", sandbox, image)
    sh("docker", "rm", "-f", sandbox, check=False)
    with open(os.path.join(out, "agent_stderr.txt"), "w") as f:
        f.writelines(stderr_lines)

    files = sh("docker", "run", "--rm", "--network", "none", image, "sh", "-c",
               "cd /work && find . -path ./spec -prune -o -type f -print | grep -v node_modules | head -200",
               check=False).stdout.split()

    grade_rel = f"out/runs/{run_id}.json"
    os.makedirs(os.path.join(ROOT, "out", "runs"), exist_ok=True)
    env = dict(os.environ, CANDIDATE_IMAGE=image, CANDIDATE_CMD="/work/minicore")
    # Runs may go in parallel, but grades go one at a time: the grader's
    # 5 s per-program limit and the benchmark's 10x-reference limit measure
    # wall-clock time, which concurrent grades would inflate. The grade
    # itself is unchanged.
    with open(os.path.join(ROOT, "out", "grade.lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        g = subprocess.run([os.path.join(ROOT, "grader", "docker_grade.sh"), "-", "--json", grade_rel],
                           cwd=ROOT, env=env, text=True, capture_output=True)
    grade = {}
    if g.returncode == 0:
        shutil.copy(os.path.join(ROOT, grade_rel), os.path.join(out, "grade.json"))
        grade = json.load(open(os.path.join(out, "grade.json")))
    result = {
        "id": run_id, "agent": args.agent, "model": args.model, "tag": args.tag,
        "agent_args": args.agent_args, "language": args.lang,
        "budget": args.budget, "budget_s": budget_s, "run": args.run, "cap_usd": args.cap,
        "wall_s": round(wall, 1), "cost_usd": round(meter.cost, 4),
        "cost_source": ("reported per call by OpenRouter (usage.cost), summed by spec-agent"
                        if args.agent == "spec-agent" and (args.model or "").startswith("openrouter:") else
                        "priced per call by spec-agent (src/pricing.ts)" if args.agent == "spec-agent" else
                        "reported by CLI" if meter.reported_cost is not None else
                        ("metered from tokens" if prices else "unknown")),
        "stop_reason": stop_reason, "image": image, "files": files,
        "score": grade.get("score"), "components": grade.get("components"), "tiers": grade.get("tiers"),
        "grade_error": None if g.returncode == 0 else g.stderr[-2000:],
    }
    with open(os.path.join(out, "result.json"), "w") as f:
        json.dump(result, f, indent=1)
    print(json.dumps({k: result[k] for k in ("id", "wall_s", "cost_usd", "stop_reason", "score")}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
