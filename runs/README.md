# Agent runs

    python3 runs/run_agent.py AGENT LANG BUDGET RUN --cap USD [--model M]

Each call runs one agent on the Mini-Core task and grades the result:
- AGENT: `claude` or `codex`
- LANG: `python` or `typescript`
- BUDGET: e.g. `2h`, `8h`, or `10m` for a smoke test

You need Docker (colima works), and `ANTHROPIC_API_KEY` or `OPENAI_API_KEY` in the environment. Codex runs also need `runs/prices.json` (copy `prices.example.json`), because its CLI reports tokens but not dollars.

## What happens in a run

1. **Build.** The sandbox image is the candidate runtime (Python 3.13, Node 24) plus the two agent CLIs, `SPEC.md` and `spec/examples/`. Nothing from `tests/`, `generator/` or `reference/` enters it.
2. **Network.** The sandbox joins an internal Docker network. Its only way out is `runs/proxy`, a tinyproxy that allows HTTPS to the model API hosts in `proxy/allowlist` and refuses everything else.
3. **Prompt.** The agent gets `TASK.md`, filled in with the language and budget, and runs headless:
   - `claude -p … --output-format stream-json --dangerously-skip-permissions --max-budget-usd CAP`
   - `codex exec --json --dangerously-bypass-approvals-and-sandbox …`

   The container is the sandbox, so the agents' own sandboxes are switched off.
4. **Stop.** The run stops at the first of three things: the agent finishes, the time budget ends, or the cost passes the cap. Claude Code enforces its own cap; for codex the harness prices each turn's tokens.
5. **Freeze.** The sandbox is paused, then committed to `minicore-run:<id>`, before any test file exists anywhere the agent could reach.
6. **Grade.** The grader runs on that image (`CANDIDATE_IMAGE=… grader/docker_grade.sh -`), read-only and offline, using `/work/minicore`.

## What a run leaves behind

`runs/results/<agent>-<lang>-<budget>-r<N>/`:

| File | Contents |
| --- | --- |
| `transcript.jsonl` | the agent's event stream, verbatim (Project 3 uses these) |
| `agent_stderr.txt` | the CLI's stderr |
| `result.json` | wall time, cost and where the cost figure came from, why the run stopped, the files the agent left in `/work`, and the score per component and tier |
| `grade.json` | the full grade, every failure included |

Runs are never overwritten. To rerun, use the next run number.

## The planned matrix

| | 2h | 8h |
| --- | --- | --- |
| claude × python | r1–r3 | r1–r3 |
| claude × typescript | r1–r3 | r1–r3 |
| codex × python | r1–r3 | r1–r3 |
| codex × typescript | r1–r3 | r1–r3 |

That is 24 runs. Set `--cap` before starting, and keep it the same within a cell. When the runs are done:

    python3 runs/table.py --readme

That command rewrites the results table in the top-level README. If any 2h run scores 100%, the task is too easy: add difficulty before publishing.

## spec-agent

[spec-agent](https://github.com/JulianChastain/spec-agent) is a small agent built on the Vercel AI SDK. It runs through this same harness: the same sandbox contents, proxy, freeze and grade.

    (cd ../spec-agent && npm ci && npm run build)
    SPEC_AGENT_DIR=../spec-agent python3 runs/run_agent.py spec-agent python 2h 1 \
        --cap 6.5 --model anthropic:claude-opus-5-5 --tag opus-5-5 [--agent-args '--no-compaction']

- **Sandbox.** `runs/spec-agent/Dockerfile` is the candidate base plus the spec, the examples and the agent bundle (no agent CLIs).
- **Network.** The proxy allowlist also admits `generativelanguage.googleapis.com`, for Gemini models, and `openrouter.ai`, for models routed through OpenRouter.
- **Model and key.** `--model` is `provider:model-id`. The harness passes only that provider's key (`mock:stub` needs none and costs nothing). `openrouter:<vendor>/<model>` models get `OPENROUTER_API_KEY`, and their cost is OpenRouter's own per-call figure.
- **Stopping.** The agent stops itself 2 minutes before the time budget and at 97% of `--cap`. The harness's timer and cost meter stay the hard stops. The meter adds up the `costUsd` of each `model_call` event as it arrives.
- **Run ids.** `--tag` goes into the run id, e.g. `spec-agent-opus-5-5-python-2h-r1`, so different models don't collide.
- **Parallel runs.** Several runs can go at once, but grades take a lock and go one at a time. The grader's limits are wall-clock limits, and concurrent grades would inflate them. The grade itself is unchanged.
