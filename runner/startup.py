"""What the Docker and no-Docker launchers share. Standard library only."""

import os
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path

from system import RUNTIME, WINDOWS


class StartupError(Exception):
    """Cannot continue. The message is shown to the user."""


def wait_until(condition: Callable[[], object], seconds: float) -> bool:
    deadline = time.monotonic() + seconds
    while not condition():
        if time.monotonic() > deadline:
            return False
        time.sleep(0.3)
    return True


def is_responding(url: str) -> bool:
    try:
        with urllib.request.urlopen(f"{url}/api/health", timeout=3):
            return True
    except (urllib.error.URLError, OSError):
        return False


def ensure_token() -> str:
    """Token the runner authenticates with. Created the first time."""
    RUNTIME.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = RUNTIME / "runner-token"
    if not path.exists() or not path.stat().st_size:
        with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as file:
            file.write(secrets.token_hex(32) + "\n")
    return path.read_text("utf-8").strip()


def python_with(*requirements: Path) -> Path:
    """Own environment with those dependencies. Updated when they change."""
    env_dir = RUNTIME / "venv"
    python = env_dir / ("Scripts/python.exe" if WINDOWS else "bin/python")
    marker = env_dir / "installed.txt"
    version = "\n".join([sys.version, *(r.read_text("utf-8") for r in requirements)])
    if python.exists() and marker.exists() and marker.read_text("utf-8") == version:
        return python
    import venv  # missing from the Windows installer's Python, which already bundles the dependencies

    print("Installing dependencies…")
    try:
        venv.create(env_dir, clear=True, with_pip=True)
    except (OSError, subprocess.CalledProcessError) as exc:
        raise StartupError(
            "Could not create the Python environment. On Debian and Ubuntu, install the python3-venv package."
        ) from exc
    command = [str(python), "-m", "pip", "install", "--quiet", "--disable-pip-version-check"]
    for requirement in requirements:
        command += ["-r", str(requirement)]
    if subprocess.run(command, check=False).returncode:
        raise StartupError("Could not install the dependencies. Check your internet connection.")
    marker.write_text(version, "utf-8")
    return python


def spawn_detached(command: list[str], log: Path, env: dict[str, str] | None = None) -> subprocess.Popen:
    """Process that keeps running after the window it was launched from is closed."""
    if WINDOWS:
        detached = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW}
    else:
        detached = {"start_new_session": True}
    with open(log, "ab") as output:
        return subprocess.Popen(
            command, stdin=subprocess.DEVNULL, stdout=output, stderr=output, env=env, **detached
        )
