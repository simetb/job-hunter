"""The no-Docker launcher, on a temporary port and folder."""

import json
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "runner"))

from data_import import import_data  # noqa: E402
from startup import StartupError, wait_until  # noqa: E402
from system import try_lock  # noqa: E402


@pytest.fixture
def launcher(tmp_path):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    web = tmp_path / "web"
    web.mkdir()
    (web / "index.html").write_text("<title>Job Hunter</title>", "utf-8")
    home = tmp_path / "Íñigo Peña"
    env = {k: v for k, v in os.environ.items() if not k.startswith("JOB_HUNTER_")}
    env |= {"JOB_HUNTER_HOME": str(home), "JOB_HUNTER_PORT": str(port), "JOB_HUNTER_WEB": str(web)}

    def run(*arguments):
        # To a file: the program that stays running must not hold the output pipe open.
        with open(tmp_path / "output.txt", "w+", encoding="utf-8") as output:
            command = [sys.executable, str(ROOT / "launcher.py"), *arguments]
            code = subprocess.run(command, env=env, stdout=output, stderr=output, timeout=90).returncode
            output.seek(0)
            return code, output.read()

    run.env = env
    run.home, run.url, run.port = home, f"http://localhost:{port}", port
    yield run
    run("close")


def fetch(url):
    with urllib.request.urlopen(url, timeout=5) as r:
        return r.read().decode()


def is_locked(path):
    with open(path, "a") as file:
        return not try_lock(file)


def test_open_and_close(launcher):
    code, output = launcher("open", "--no-browser")
    assert code == 0, output + (launcher.home / "runtime/launcher.log").read_text("utf-8")
    assert "Job Hunter</title>" in fetch(launcher.url)
    connected = lambda: json.loads(fetch(f"{launcher.url}/api/search"))["runner_connected"]  # noqa: E731
    assert wait_until(connected, 20)
    assert (launcher.home / "data/preferences.json").exists()
    assert launcher("open", "--no-browser")[0] == 0  # it was already open
    code, output = launcher("import", str(launcher.home))
    assert code == 1 and "Close Job Hunter" in output

    assert launcher("close")[0] == 0
    assert not is_locked(launcher.home / "runtime/worker.lock")
    with pytest.raises(OSError):
        fetch(launcher.url)


def test_it_restarts_after_an_update(launcher):
    assert launcher("open", "--no-browser")[0] == 0
    marker = launcher.home / "runtime/version"
    current = marker.read_text("utf-8")
    code, output = launcher("open", "--no-browser")
    assert code == 0 and "closed" not in output
    marker.write_text("0.0.1 /other", "utf-8")
    code, output = launcher("open", "--no-browser")
    assert code == 0 and "closed" in output and marker.read_text("utf-8") == current


@pytest.mark.skipif(sys.platform == "win32", reason="the simulated browser is a script")
def test_own_window(launcher, tmp_path):
    """Closing the window closes the program, and the other way round."""
    fake = tmp_path / "browser"
    fake.write_text(f"#!/bin/sh\necho $$ \"$@\" >> {tmp_path}/windows\nexec sleep 60\n")
    fake.chmod(0o755)
    launcher.env["JOB_HUNTER_BROWSER"] = str(fake)
    lock = launcher.home / "runtime/window.lock"
    opened = lambda: (tmp_path / "windows").read_text().splitlines() if (tmp_path / "windows").exists() else []  # noqa: E731

    assert launcher("open")[0] == 0
    assert wait_until(lambda: len(opened()) == 1, 10)
    pid, first, *_ = opened()[0].split()
    assert first == f"--app=http://jobhunter.localhost:{launcher.port}/?window"
    os.kill(int(pid), signal.SIGTERM)
    assert wait_until(lambda: not is_locked(launcher.home / "runtime/launcher.lock"), 20)

    assert launcher("open")[0] == 0
    assert wait_until(lambda: len(opened()) == 2 and is_locked(lock), 10)
    assert launcher("close")[0] == 0
    assert not is_locked(lock)
    with pytest.raises(OSError):
        os.kill(int(opened()[1].split()[0]), 0)


def test_if_the_program_dies_the_runner_ends(launcher):
    assert launcher("open", "--no-browser")[0] == 0
    lock = launcher.home / "runtime/worker.lock"
    assert wait_until(lambda: lock.exists() and is_locked(lock), 20)
    if sys.platform == "win32":
        query = "Get-CimInstance Win32_Process | Where-Object CommandLine -like '*launcher.py* serve' | ForEach-Object ProcessId"
        pids = subprocess.run(["powershell", "-NoProfile", "-Command", query], capture_output=True, text=True).stdout
        for pid in pids.split():
            subprocess.run(["taskkill", "/F", "/PID", pid], capture_output=True)
    else:
        for process in Path("/proc").glob("[0-9]*"):
            try:
                data = (process / "environ").read_bytes(), (process / "cmdline").read_bytes()
            except OSError:
                continue
            if str(launcher.home).encode() in data[0] and b"serve" in data[1]:
                os.kill(int(process.name), signal.SIGKILL)
    assert wait_until(lambda: not is_locked(launcher.home / "runtime/launcher.lock"), 10)
    assert wait_until(lambda: not is_locked(lock), 20)
    time.sleep(1)
    assert launcher("open", "--no-browser")[0] == 0


def test_port_in_use(launcher):
    with socket.socket() as s:
        s.bind(("127.0.0.1", launcher.port))
        s.listen()
        code, output = launcher("open", "--no-browser")
    assert code == 1 and "Another program is using port" in output


@pytest.fixture
def other(tmp_path):
    data = tmp_path / "other/data"
    (data / "cvs").mkdir(parents=True)
    (data / "profile.md").write_text("# Íñigo", "utf-8")
    (data / "preferences.json").write_text("{}", "utf-8")
    (data / "run.json").write_text('{"status": "completed"}', "utf-8")
    (data / "cvs" / "a.pdf").write_bytes(b"%PDF-")
    (data / "foreign.txt").write_text("not copied", "utf-8")
    return data


def test_import(other, tmp_path):
    target = tmp_path / "home/data"
    assert import_data(other.parent, target) == (4, None)
    assert (target / "profile.md").read_text("utf-8") == "# Íñigo" and (target / "cvs/a.pdf").exists()
    assert not (target / "foreign.txt").exists()

    with pytest.raises(StartupError, match="already has data"):
        import_data(other, target)
    (target / "profile.md").write_text("own", "utf-8")
    _, previous = import_data(other, target, replace=True)
    assert (previous / "profile.md").read_text("utf-8") == "own"
    assert (target / "profile.md").read_text("utf-8") == "# Íñigo"
    assert sorted(p.name for p in target.parent.iterdir()) == ["data", previous.name]


def test_old_names_are_imported(other, tmp_path):
    """An installation written by the Spanish-named version keeps its template and AI files, under the new names."""
    (other / "plantilla.pdf").write_bytes(b"%PDF-")
    (other / "ia-externa.json").write_text("{}", "utf-8")
    target = tmp_path / "home/data"
    import_data(other, target)
    assert (target / "template.pdf").exists() and (target / "external-ai.json").exists()
    assert not (target / "plantilla.pdf").exists()


@pytest.mark.parametrize(
    ("file", "content", "error"),
    [("run.json", '{"status": "searching"}', "work in progress"), ("run.json", '{"estado": "buscando"}', "work in progress"), ("tasks.json", "[{", "is corrupted")],
)
def test_nothing_is_half_imported(other, tmp_path, file, content, error):
    (other / file).write_text(content, "utf-8")
    with pytest.raises(StartupError, match=error):
        import_data(other, tmp_path / "home/data")
    assert not (tmp_path / "home/data").exists()
    with pytest.raises(StartupError, match="No Job Hunter data"):
        import_data(tmp_path / "home", tmp_path / "x")


def test_batches_and_the_pace_of_each_portal_are_imported(other, tmp_path):
    batches = {"batches": [], "portal_clock": {"linkedin.com": "2026-12-18T10:05:00+00:00"}}
    (other / "batches.json").write_text(json.dumps(batches), "utf-8")
    target = tmp_path / "home/data"
    import_data(other, target)
    assert json.loads((target / "batches.json").read_text("utf-8")) == batches


def test_old_format_data_is_converted_when_imported(other, tmp_path):
    (other / "run.json").write_text('{"estado": "completado"}', "utf-8")
    target = tmp_path / "home/data"
    import_data(other, target)
    assert json.loads((target / "run.json").read_text("utf-8"))["status"] == "completed"
