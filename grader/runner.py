"""Running a candidate on programs: one fresh process per program, a
wall-clock limit, and only the first line of stdout kept."""
import os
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


class LocalRunner:
    """Runs `IMPL run FILE` as a subprocess on this machine."""

    def __init__(self, impl: str, timeout: float = TIMEOUT):
        self.impl = os.path.abspath(impl)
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
