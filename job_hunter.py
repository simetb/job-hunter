#!/usr/bin/env python3
"""Start and stop the Docker version: the containers and the local runner.

    python3 job_hunter.py start
    python3 job_hunter.py stop

Uses only the standard library. The runner's dependencies are installed in .runtime/venv.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "runner"))

from startup import StartupError, ensure_token, is_responding, python_with, spawn_detached, wait_until  # noqa: E402
from system import DATA, RUNTIME, STOP_FILE, is_root, runner_running, utf8_output  # noqa: E402

URL = "http://jobhunter.localhost:3000"  # the one opened in the browser
LOCAL_URL = "http://127.0.0.1:3000"
LOG = RUNTIME / "worker.log"


def compose(*arguments: str) -> None:
    env = dict(os.environ)
    if hasattr(os, "getuid"):  # the files in data/ stay yours
        env |= {"HOST_UID": str(os.getuid()), "HOST_GID": str(os.getgid())}
    if subprocess.run(["docker", "compose", *arguments], cwd=ROOT, env=env, check=False).returncode:
        raise StartupError("Docker Compose failed. Check that Docker is running.")


def start_runner(python: Path) -> None:
    if runner_running():
        print("The local runner was already running.")
        return
    process = spawn_detached([str(python), str(ROOT / "runner" / "worker.py")], LOG)
    if not wait_until(lambda: process.poll() is not None or runner_running(), 15) or process.poll() is not None:
        raise StartupError(f"The local runner did not start. Check {LOG}")


def start() -> None:
    if is_root():
        raise StartupError("Use your regular user, without sudo.")
    if not shutil.which("docker"):
        raise StartupError("Docker is not installed on the system.")
    if not shutil.which("claude") and not shutil.which("codex"):
        print("Warning: neither 'claude' nor 'codex' was found. You will need an external AI through its API.", file=sys.stderr)
    DATA.mkdir(exist_ok=True)
    ensure_token()
    python = python_with(ROOT / "runner" / "requirements.txt")
    compose("up", "--build", "--detach")
    print("Waiting for the backend…")
    if not wait_until(lambda: is_responding(LOCAL_URL), 60):
        raise StartupError("The backend does not respond. Check: docker compose logs")
    start_runner(python)
    print(f"\nJob Hunter available at {URL}")


def stop() -> None:
    if runner_running():
        STOP_FILE.touch()
        if not wait_until(lambda: not runner_running(), 45):
            raise StartupError(f"The local runner does not stop. Check {LOG}")
    compose("down")
    print("Job Hunter stopped.")


if __name__ == "__main__":
    utf8_output()
    commands = {"start": start, "stop": stop}
    if len(sys.argv) != 2 or sys.argv[1] not in commands:
        sys.exit(__doc__)
    try:
        commands[sys.argv[1]]()
    except StartupError as exc:
        sys.exit(f"ERROR: {exc}")
