"""Running a candidate on programs: one fresh process per program, a
wall-clock limit, and only the first line of stdout kept."""
import os
import re
import signal
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

TIMEOUT = 5.0


@dataclass(frozen=True)
class Result:
    status: str  # "ok" (the process exited in time) or "timeout"
    line: str  # first line of stdout, without the newline
    stderr: str
    seconds: float


def _first_line(out: bytes) -> str:
    return out.decode("utf-8", errors="replace").split("\n", 1)[0].rstrip("\r")


def resolve_impl(impl: str) -> str:
    """IMPL may be the `minicore` executable or a directory containing it."""
    if os.path.isdir(impl):
        impl = os.path.join(impl, "minicore")
    return os.path.abspath(impl)


class LocalRunner:
    """Runs `IMPL run FILE` as a subprocess on this machine."""

    def __init__(self, impl: str, timeout: float = TIMEOUT):
        self.impl = resolve_impl(impl)
        self.timeout = timeout

    def run(self, source: str) -> Result:
        with tempfile.TemporaryDirectory(prefix="minicore-") as tmp:
            path = os.path.join(tmp, "program.mc")
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(source)
            start = time.monotonic()
            # A new session, so a timeout kills the candidate's children too.
            proc = subprocess.Popen(
                [self.impl, "run", path],
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                cwd=tmp, start_new_session=True,
            )
            try:
                out, err = proc.communicate(timeout=self.timeout)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
                out, err = proc.communicate()
                return Result("timeout", _first_line(out), err.decode(errors="replace"),
                              time.monotonic() - start)
            return Result("ok", _first_line(out), err.decode(errors="replace")[-2000:],
                          time.monotonic() - start)


# Runs inside the candidate container for each program: write stdin to a
# fresh file, run the candidate on it under `timeout`, clean up, and report
# the elapsed time on the last line of stderr, so it excludes the cost of
# `docker exec` itself. Exit status 124 (or 137, if the candidate ignored
# SIGTERM) means the time ran out.
_IN_CONTAINER = (
    'f=$(mktemp /tmp/program.XXXXXX.mc) && cat > "$f" && cd /tmp && s=$(date +%s%N) && '
    'timeout -k 1 {timeout} {cmd} run "$f"; rc=$?; e=$(date +%s%N); rm -f "$f"; '
    'echo "__elapsed_ns=$((e - s))" >&2; exit $rc'
)
_ELAPSED = re.compile(r"__elapsed_ns=(\d+)\s*$")


class DockerRunner:
    """Runs each program with `docker exec` in a long-lived candidate
    container. The container is started read-only and without a network
    (grader/docker_grade.sh), and only the program text crosses into it."""

    def __init__(self, container: str, cmd: str = "/impl/minicore", timeout: float = TIMEOUT):
        self.container = container
        self.script = _IN_CONTAINER.format(timeout=timeout, cmd=cmd)
        self.timeout = timeout

    def run(self, source: str) -> Result:
        start = time.monotonic()
        try:
            proc = subprocess.run(
                ["docker", "exec", "-i", self.container, "sh", "-c", self.script],
                input=source.encode("utf-8"), capture_output=True,
                # docker exec itself can hang if the daemon is overloaded.
                timeout=self.timeout + 30,
            )
        except subprocess.TimeoutExpired as e:
            return Result("timeout", _first_line(e.stdout or b""), "", time.monotonic() - start)
        status = "timeout" if proc.returncode in (124, 137) else "ok"
        stderr = proc.stderr.decode(errors="replace")
        m = _ELAPSED.search(stderr)
        seconds = int(m.group(1)) / 1e9 if m else time.monotonic() - start
        return Result(status, _first_line(proc.stdout), _ELAPSED.sub("", stderr)[-2000:], seconds)


def default_jobs() -> int:
    # Leave headroom so the 5 s limit measures the candidate, not contention.
    return max(1, (os.cpu_count() or 2) // 2)


def run_all(runner, tests, jobs: int | None = None, progress=None) -> dict[str, Result]:
    """Run every test, in parallel; returns {test id: Result}."""
    results = {}
    with ThreadPoolExecutor(max_workers=jobs or default_jobs()) as pool:
        futures = {pool.submit(runner.run, t.source): t for t in tests}
        for i, fut in enumerate(futures):
            results[futures[fut].id] = fut.result()
            if progress:
                progress(i + 1, len(tests))
    return results
