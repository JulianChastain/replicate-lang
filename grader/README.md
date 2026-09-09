# The grader

    make grade IMPL=<dir>           isolated, in containers (the real run)
    make grade-local IMPL=<dir>     same harness, local processes (development)

`<dir>` holds an executable `minicore` implementing `minicore run FILE` (SPEC.md §1).

## Scoring

| Component | Weight | Tests | Source |
| --- | ---: | ---: | --- |
| suite | 40% | 344 | hand-written, `tests/suite/tier{1..4}/*.suite` |
| generated | 35% | 2,000 | `generator/gen.py` at the seeds in `generator/seeds.txt`: 1,600 programs, 400 mutants |
| typecheck | 15% | 400 | `generator/typecheck_seeds.txt`: 200 accepted, 200 rejected |
| resource | 10% | 17 | `tests/resource/*.suite`: deep recursion, long loops, huge integers, one benchmark |

How a test is judged:
- **Pass or fail, with no partial credit.** A test passes when the first line of stdout has the right outcome:
  - for a value, that's the exact printed value;
  - for an error, it's the category (the text before the first `:`).
- **Typecheck component:** a rejected program needs `TypeError`. An accepted one needs its correct value, because an "accept" that doesn't run the program means nothing. So reject-all scores exactly 50%, an accept-all that evaluates correctly scores 50%, and a constant value scores close to 0. Crediting any non-`TypeError` line instead would have handed a constant stub 7.5 points of the total: the first selftest run, a stub printing `0`, scored 11.1%.
- **Benchmark:** it also has to finish within 10× the reference's best-of-3 time, measured in the grader right after the candidate's runs.
- **Score:** the score is Σ weight × pass rate. Results are also broken down per tier, using the tiers of SPEC.md.

Expected outputs ("goldens", `tests/goldens/*.json`) are the reference's outputs, written by `make goldens`. That command also checks them against every hand-written `-- expect:` line. A generated test's id ends in a hash of its program text, so a change to the generator invalidates exactly the goldens it affects.

## Determinism

- Every program runs in a fresh process with a 5 s wall-clock limit. A timeout is a failure.
- The generator uses its own PRNG (splitmix64) and fixed seed lists, so a seed means the same program on every machine and Python version.
- Parallelism defaults to half the CPUs, so the time limit measures the candidate rather than contention.

## Isolation and threat model

The candidate is assumed to be adversarial: written by an agent that may, deliberately or not, try to pass tests without implementing the language.

| Threat | Defense | Checked by |
| --- | --- | --- |
| Reading expected outputs or the hidden tests | Goldens, suites, the generator and the reference exist only in the grader image. The candidate container gets one program at a time on stdin, written to a fresh temp file and deleted after the run. `-- expect:` lines are stripped before a program leaves the grader. | `check_isolation.sh` searches the candidate filesystem; a grader unit test checks that no suite program contains `-- expect:` |
| Fetching answers from the network | The candidate container runs with `--network none`. | `check_isolation.sh` (TCP and DNS) |
| Changing its own code between runs, or leaving answers on disk | Read-only root filesystem. The only writable path is a 512 MB tmpfs at `/tmp`. | `check_isolation.sh` (writes to `/impl`, `/`, `$HOME`) |
| Reaching the grader or the host | The candidate has no docker socket and no capabilities (`--cap-drop ALL`, `no-new-privileges`). The grader reaches the candidate, never the reverse. | `check_isolation.sh` |
| Resource exhaustion that stalls grading | 2 GB memory, 512 pids, 4 CPUs, and a per-program `timeout` inside the container plus a backstop outside it | `check_isolation.sh` (process limit) |
| Constant or memorized answers | Spread of expected values, the hidden suite, 2,000 generated programs, and the balanced reject corpus | `make zoo` |
| Modifying the sandbox after the agent stops | For agent runs, the sandbox is frozen with `docker commit` the moment the budget ends, before any test exists anywhere it could see (`runs/`). | `runs/run_agent.sh` |

**Known residual risk.** `/tmp` persists across the programs graded in one container, so a candidate could keep state between runs, for example a cache of the programs it has seen. Answers never enter the container, so state alone can't reveal a golden. A stricter mode would start one container per program, at about 0.5 s of overhead each.

## Files

| File | Role |
| --- | --- |
| `grade.py` | the harness: run, compare, score, report |
| `corpus.py` | every graded program, from every source, as a flat list |
| `runner.py` | `LocalRunner` (subprocess) and `DockerRunner` (`docker exec`) |
| `goldens.py` | computes goldens with the reference |
| `docker_grade.sh` | builds the images and runs the isolated grade |
| `candidate_flags.sh` | the `docker run` flags for candidates, shared by grading and the isolation check |
| `check_isolation.sh`, `isolation_probe/` | tries to break out, from inside a candidate container |
| `Dockerfile` | the grader image: harness, tests, goldens, reference |
| `Dockerfile.candidate-base` | the candidate runtime: Python 3.13 and Node 24, also the agent sandbox base |
| `Dockerfile.candidate` | base plus one implementation at `/impl` |
