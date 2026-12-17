"""Check the runner: cancellation, orderly stop and single instance."""

import json
import os
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
# An agent that never finishes and has launched another process, like the real CLIs.
SLOW_AGENT = """
import subprocess, sys, time
child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
open(sys.argv[1], "w").write(str(child.pid))
print("working", flush=True)
time.sleep(60)
"""


def alive(pid: int) -> bool:
    if os.name == "nt":
        command = ["tasklist", "/FI", f"PID eq {pid}", "/NH", "/FO", "CSV"]
        return f'"{pid}"' in subprocess.run(command, capture_output=True, text=True).stdout
    try:
        # A zombie process has already finished, even if its parent has not reaped it.
        return Path(f"/proc/{pid}/stat").read_text().rpartition(")")[2].split()[0] != "Z"
    except FileNotFoundError:
        return False


def wait_for(condition, seconds: float = 15) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.1)
    return False


@pytest.fixture
def runner(tmp_path):
    """Real runner against a fake backend, with an agent that never finishes."""
    received: list[tuple[str, dict]] = []
    state = {"cancel": False, "delivered": False}

    class Api(BaseHTTPRequestHandler):
        def do_POST(self):
            data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            route = self.path.rpartition("/")[2]
            received.append((route, data))
            response = {}
            if route == "claim" and not state["delivered"]:
                state["delivered"] = True
                response = {"work": {"type": "search", "id": "a" * 32, "provider": "claude", "model": ""}}
            self.send_response(409 if route == "events" and state["cancel"] else 200)
            self.end_headers()
            self.wfile.write(json.dumps(response).encode())

        def log_message(self, *_):
            pass

    server = HTTPServer(("127.0.0.1", 0), Api)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    (tmp_path / "runner-token").write_text("x" * 64)
    (tmp_path / "slow.py").write_text(SLOW_AGENT)
    bootstrap = (
        f"import sys; sys.path.insert(0, {str(ROOT / 'runner')!r}); import worker; "
        f"worker.AGENT_CMD = [sys.executable, {str(tmp_path / 'slow.py')!r}, {str(tmp_path / 'pid')!r}]; "
        "sys.exit(worker.main())"
    )
    env = os.environ | {
        "JOB_HUNTER_RUNTIME_DIR": str(tmp_path),
        "JOB_HUNTER_API": f"http://127.0.0.1:{server.server_port}/api/runner",
    }
    command = [sys.executable, "-c", bootstrap]
    process = subprocess.Popen(command, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8")
    assert wait_for(lambda: (tmp_path / "pid").exists() and (tmp_path / "pid").read_text())
    child = int((tmp_path / "pid").read_text())
    yield process, child, received, state, (command, env)
    if process.poll() is None:  # orderly stop: also closes the agent and its children
        (tmp_path / "stop").touch()
        process.wait(timeout=30)
    server.shutdown()


def test_cancelling_also_ends_child_processes(runner):
    process, child, _, state, _ = runner
    assert alive(child)
    state["cancel"] = True
    assert wait_for(lambda: not alive(child))
    assert process.poll() is None  # it keeps serving work


def test_orderly_stop(runner, tmp_path):
    process, child, received, _, _ = runner
    (tmp_path / "stop").touch()
    assert process.wait(timeout=20) == 0
    assert not alive(child) and not (tmp_path / "stop").exists()
    assert ("finish", {"id": "a" * 32, "error": "The local runner was stopped.", "result": None}) in received


def test_only_one_runner(runner):
    command, env = runner[4]
    r = subprocess.run(command, env=env, capture_output=True, text=True, encoding="utf-8", timeout=20)
    assert r.returncode == 1 and "A runner is already running" in r.stderr
