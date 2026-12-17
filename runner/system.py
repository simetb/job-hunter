"""What differs between Linux, macOS and Windows: locks, processes and paths."""

import os
import signal
import subprocess
import sys
from pathlib import Path
from typing import IO

WINDOWS = sys.platform == "win32"
ROOT = Path(__file__).resolve().parent.parent
RUNTIME = Path(os.environ.get("JOB_HUNTER_RUNTIME_DIR") or ROOT / ".runtime")
DATA = Path(os.environ.get("JOB_HUNTER_DATA_DIR") or ROOT / "data")

WORKER_LOCK = RUNTIME / "worker.lock"
# Its existence asks the runner to stop: Windows cannot signal it instead.
STOP_FILE = RUNTIME / "stop"


def utf8_output() -> None:
    """Windows uses another encoding when the output is not a console."""
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)  # type: ignore[union-attr]


def is_root() -> bool:
    return hasattr(os, "geteuid") and os.geteuid() == 0


def try_lock(file: IO) -> bool:
    """Exclusive non-blocking lock. The system releases it even if the process dies."""
    try:
        if WINDOWS:
            import msvcrt

            file.seek(0)
            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    return True


def runner_running() -> bool:
    if not WORKER_LOCK.exists():
        return False
    with open(WORKER_LOCK, "a") as file:
        return not try_lock(file)


def own_process_group() -> dict:
    """Popen arguments so the process and all its children can be terminated later."""
    if WINDOWS:
        return {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW}
    return {"start_new_session": True}


def kill_tree(process: subprocess.Popen) -> None:
    """Terminate a process created with `own_process_group` and all its children."""
    if WINDOWS:
        if process.poll() is None:
            subprocess.run(
                ["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True, check=False
            )
            process.wait(timeout=10)
        return
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(process.pid, sig)
        except ProcessLookupError:
            return
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass
