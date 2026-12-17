#!/usr/bin/env python3
"""Local runner: polls the backend and launches `agent.py` for each work item.

It runs as the host's regular user.
"""

import json
import os
import queue
import re
import signal
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

from system import (
    ROOT,
    RUNTIME,
    STOP_FILE,
    WORKER_LOCK,
    is_root,
    kill_tree,
    own_process_group,
    try_lock,
    utf8_output,
)

AGENT_CMD = [sys.executable, str(ROOT / "runner" / "agent.py")]
API = os.environ.get("JOB_HUNTER_API", "http://127.0.0.1:3000/api/runner")
TIMEOUT_S = int(os.environ.get("JOB_HUNTER_TIMEOUT", "1800"))
PROVIDERS = ("claude", "codex", "api")
INTERVAL_S = 2
FILTERING_MARKER = "PHASE: FILTERING"
RESULT_MARKER = "RESULT: "


class Cancelled(Exception):
    """The backend no longer considers the work active."""


class Stopped(Exception):
    """The runner was asked to stop."""


def stop(*_: object) -> None:
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    raise Stopped


def log(message: str) -> None:
    print(time.strftime("%Y-%m-%d %H:%M:%S"), message, flush=True)


class Backend:
    def __init__(self, token: str) -> None:
        self._token = token

    def post(self, path: str, data: dict | None = None) -> dict:
        request = urllib.request.Request(
            f"{API}/{path}",
            data=json.dumps(data or {}).encode(),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {self._token}"},
        )
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                return json.loads(response.read() or b"{}")
        except urllib.error.HTTPError as exc:
            if exc.code == 409:
                raise Cancelled from exc
            raise

    def finish(
        self, run_id: str, error: str | None, result: dict | None = None, attempts: int = 15
    ) -> None:
        for _ in range(attempts):
            try:
                self.post("finish", {"id": run_id, "error": error, "result": result})
                return
            except Cancelled:
                return
            except OSError as exc:
                log(f"Could not report the end: {exc}")
                time.sleep(INTERVAL_S)


def read_output(process: subprocess.Popen, lines: queue.Queue) -> None:
    for line in process.stdout:  # type: ignore[union-attr]
        line = line.rstrip("\n")
        # The result goes whole; the rest are log lines.
        lines.put(line if line.startswith(RESULT_MARKER) else line[:4000])


def drain(lines: queue.Queue, limit: int = 200) -> list[str]:
    batch: list[str] = []
    while len(batch) < limit:
        try:
            batch.append(lines.get_nowait())
        except queue.Empty:
            break
    return batch


def check_stop() -> None:
    if STOP_FILE.exists():
        raise Stopped


def command(work: dict) -> list[str]:
    """Translate a work item into one of the allowed commands."""
    model = work["model"]
    if not re.fullmatch(r"([A-Za-z0-9@][A-Za-z0-9._:/@\[\]-]{0,119})?", model):
        raise ValueError("Unsupported model")
    if work["type"] == "search" and work["provider"] in PROVIDERS:
        return [*AGENT_CMD, "search", work["provider"], model]
    if work["type"] == "application" and re.fullmatch(r"[0-9]{6,20}|[0-9a-f]{16}", work["id"]):
        return [*AGENT_CMD, "apply", work["id"], model]
    if (
        work["type"] == "task"
        and work["provider"] in PROVIDERS
        and re.fullmatch(r"[0-9a-f]{32}", work["id"])
    ):
        return [*AGENT_CMD, "task", work["provider"], work["id"], model]
    raise ValueError("Unsupported work item")


def execute(backend: Backend, work: dict) -> tuple[str | None, dict | None]:
    """Run the work item. Return the error, or None, and the result the agent reports."""
    run_id = work["id"]
    process = subprocess.Popen(
        command(work),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        **own_process_group(),
    )
    lines: queue.Queue = queue.Queue()
    reader = threading.Thread(target=read_output, args=(process, lines), daemon=True)
    reader.start()
    deadline = time.monotonic() + TIMEOUT_S
    pending: list[str] = []
    error: str | None = None
    result: dict | None = None

    try:
        while True:
            finished = not reader.is_alive()
            for line in drain(lines):
                if line.startswith(RESULT_MARKER):
                    result = json.loads(line.removeprefix(RESULT_MARKER))
                    continue
                if line.startswith("ERROR: "):
                    error = line.removeprefix("ERROR: ")
                pending.append(line)
            filtering = any(FILTERING_MARKER in line for line in pending)
            try:
                # With no new lines it works as a heartbeat.
                backend.post(
                    "events",
                    {"id": run_id, "lines": pending[:500], "filtering": filtering},
                )
                pending = pending[500:]
            except OSError as exc:
                log(f"Backend unavailable: {exc}")
            if finished and lines.empty() and not pending:
                break
            if time.monotonic() > deadline:
                return f"The {TIMEOUT_S // 60}-minute limit was exceeded.", None
            check_stop()
            time.sleep(1)
        code = process.wait()
    finally:
        kill_tree(process)

    if code != 0:
        return error or f"The agent exited with code {code}.", None
    return None, result


def watch_parent() -> None:
    """Input closes when the program that launched the runner disappears, even abruptly."""
    os.read(0, 1)  # bypasses the sys.stdin buffer, which would block Python's exit
    STOP_FILE.touch()


def main() -> int:
    utf8_output()
    if is_root():
        print("The runner must not be started as root.", file=sys.stderr)
        return 1
    with open(WORKER_LOCK, "a") as lock:
        if not try_lock(lock):
            print("A runner is already running.", file=sys.stderr)
            return 1
        STOP_FILE.unlink(missing_ok=True)
        if "--with-parent" in sys.argv:
            threading.Thread(target=watch_parent, daemon=True).start()

        backend = Backend((RUNTIME / "runner-token").read_text("utf-8").strip())
        signal.signal(signal.SIGTERM, stop)
        signal.signal(signal.SIGINT, stop)
        log("Runner started")
        run_id: str | None = None
        try:
            while True:
                run_id = None
                try:
                    work = backend.post("claim").get("work")
                except (OSError, ValueError) as exc:
                    log(f"Backend unavailable: {exc}")
                    work = None
                if work:
                    run_id = work["id"]
                    result = None
                    log(f"Work {work['type']} {run_id}")
                    try:
                        error, result = execute(backend, work)
                    except Cancelled:
                        log("Work cancelled by the backend")
                        continue
                    except (OSError, ValueError) as exc:
                        error = f"Could not run the work item: {exc}"
                    log(f"Work finished: {error or 'success'}")
                    backend.finish(run_id, error, result)
                check_stop()
                time.sleep(INTERVAL_S)
        except Stopped:
            if run_id:
                backend.finish(run_id, "The local runner was stopped.", attempts=1)
            STOP_FILE.unlink(missing_ok=True)
            log("Runner stopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
