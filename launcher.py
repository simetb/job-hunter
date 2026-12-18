#!/usr/bin/env python3
"""Job Hunter without Docker: one program that serves the web app and runs the work.

    python3 launcher.py open [--browser | --no-browser]   in its own window, in the browser or without showing it
    python3 launcher.py close
    python3 launcher.py import FOLDER [--replace]   copy the data of another installation

With `--desktop`, `open` and `close` show their messages in windows or notifications: the menu shortcuts use it.

Data is stored in your user's data folder, not next to the program.
"""

import importlib.util
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "runner"))


def app_home_dir() -> Path:
    if configured := os.environ.get("JOB_HUNTER_HOME"):
        return Path(configured)
    if sys.platform == "win32":
        return Path(os.environ["LOCALAPPDATA"]) / "JobHunter"
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support/JobHunter"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "job-hunter"


APP_HOME = app_home_dir()
PORT = int(os.environ.get("JOB_HUNTER_PORT") or 3000)
URL = f"http://jobhunter.localhost:{PORT}"  # the one opened in the browser
LOCAL_URL = f"http://127.0.0.1:{PORT}"
# `system` reads these paths when imported, here and in the child processes.
os.environ["JOB_HUNTER_DATA_DIR"] = str(APP_HOME / "data")
os.environ["JOB_HUNTER_RUNTIME_DIR"] = str(APP_HOME / "runtime")
os.environ["JOB_HUNTER_API"] = f"http://127.0.0.1:{PORT}/api/runner"

from data_import import import_data as copy_data  # noqa: E402
from startup import StartupError, ensure_token, is_responding, python_with, spawn_detached, wait_until  # noqa: E402
from system import DATA, RUNTIME, STOP_FILE, WINDOWS, is_root, kill_tree, own_process_group, try_lock, utf8_output  # noqa: E402
from window import WINDOW_LOCK, find_browser, is_window_open, open_window  # noqa: E402

LOCK = RUNTIME / "launcher.lock"
CLOSE_FILE = RUNTIME / "close"  # its existence asks the program to finish
LOG = RUNTIME / "launcher.log"
VERSION_FILE = RUNTIME / "version"  # which copy of the program is running
# A copy started before the files were renamed still holds and watches these. Updating while it
# runs is only possible if we can see it and ask it to close through them.
LEGACY_LOCK = RUNTIME / "programa.lock"
LEGACY_CLOSE_FILE = RUNTIME / "cerrar"
THIS_VERSION = f"{(ROOT / 'VERSION').read_text('utf-8').strip()} {ROOT}"
MAX_LOG_SIZE = 2 * 1024 * 1024
DEPENDENCIES = ("fastapi", "uvicorn", "weasyprint", "pypdfium2", "PIL")


# --- Commands ----------------------------------------------------------------


def is_running() -> bool:
    for lock in (LOCK, LEGACY_LOCK):
        if lock.exists():
            with open(lock, "a") as file:
                if not try_lock(file):
                    return True
    return False


def port_in_use() -> bool:
    for family, address in ((socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")):
        try:
            with socket.socket(family, socket.SOCK_STREAM) as s:
                s.settimeout(1)
                if s.connect_ex((address, PORT)) == 0:
                    return True
        except OSError:  # no IPv6
            pass
    return False


def web_dir() -> Path:
    """The built web app: next to the installed program or, in a source checkout, the one in `frontend`."""
    configured = os.environ.get("JOB_HUNTER_WEB")
    for folder in (Path(configured),) if configured else (ROOT / "web", ROOT / "frontend" / "dist"):
        if (folder / "index.html").is_file():
            return folder
    raise StartupError("The built web app is missing. In the frontend folder, run: npm ci && npm run build")


def has_work() -> bool:
    """Whether any work is running or queued."""
    # The running copy may be an older one, which answers with Spanish keys and statuses.
    busy = {
        "pending", "running", "searching", "filtering", "creating_cv", "queued", "applying", "preparing",
        "pendiente", "en_curso", "buscando", "filtrando", "creando_cv", "preparando",
    }  # fmt: skip
    for path in ("search", "tasks", "applications"):
        with urllib.request.urlopen(f"{LOCAL_URL}/api/{path}", timeout=5) as response:
            data = json.load(response)
        items = [data.get("search") or data.get("busqueda") or {}] if isinstance(data, dict) else data
        if any((i.get("status") or i.get("estado")) in busy for i in items):
            return True
    return False


def close_if_other_version() -> None:
    """After an update the previous version is still running. It is left alone if it is working."""
    if not is_running() or (VERSION_FILE.exists() and VERSION_FILE.read_text("utf-8") == THIS_VERSION):
        return
    try:
        if has_work():
            return
    except (OSError, ValueError):  # it is starting or closing
        return
    close_app()


def open_app(where: str = "window", desktop: bool = False) -> None:
    if is_root():
        raise StartupError("Use your regular user, without sudo.")
    close_if_other_version()
    if not is_running():
        if port_in_use():
            raise StartupError(
                f"Another program is using port {PORT}. If it is the Docker version of Job Hunter, stop it first."
            )
        web_dir()
        ensure_token()
        python = console_python(sys.executable)
        if not all(importlib.util.find_spec(d) for d in DEPENDENCIES):
            if desktop and not (RUNTIME / "venv" / "installed.txt").exists():
                notify("Preparing the first launch. It can take a few minutes.")
            python = python_with(ROOT / "backend/requirements.txt", ROOT / "runner/requirements.txt")
        CLOSE_FILE.unlink(missing_ok=True)
        LEGACY_CLOSE_FILE.unlink(missing_ok=True)
        if LOG.exists() and LOG.stat().st_size > MAX_LOG_SIZE:
            LOG.replace(LOG.with_suffix(".previous.log"))
        process = spawn_detached([str(python), str(ROOT / "launcher.py"), "serve"], LOG)
        if not wait_until(lambda: process.poll() is not None or is_responding(LOCAL_URL), 60) or process.poll() is not None:
            raise StartupError(f"Job Hunter could not start. The reason is in {LOG}")
    elif not wait_until(lambda: is_responding(LOCAL_URL), 30):
        raise StartupError(f"Job Hunter is running, but it does not respond at {URL}. Check {LOG}")
    print(f"Job Hunter available at {URL}")
    if where == "window" and find_browser():
        spawn_detached([str(console_python(sys.executable)), str(ROOT / "launcher.py"), "window"], LOG)
    elif where:
        webbrowser.open(URL)


def console_python(python: str) -> Path:
    """pythonw.exe has no output, and the log would be lost."""
    return Path(python).with_name("python.exe") if WINDOWS else Path(python)


def window() -> None:
    """Show the window and, when it is closed, close the program once no work is left. Started by `open`."""
    with open(WINDOW_LOCK, "a") as lock:
        first = try_lock(lock)
        process = open_window(find_browser() or "", URL)
        if not first:  # added to the browser of the one already open, which is the one that decides
            return
        while process.poll() is None:
            if not is_running():
                kill_tree(process)
                return
            time.sleep(0.5)
    seconds = 0
    while is_running() and not is_window_open():
        try:
            if seconds % 5 == 0 and not has_work():
                close_app()
                return
        except (OSError, ValueError):  # it is closing
            pass
        if seconds == 0:
            notify("Work is still in progress. Job Hunter will close when it finishes.")
        seconds += 1
        time.sleep(1)


def close_app() -> None:
    if is_running():
        CLOSE_FILE.touch()
        LEGACY_CLOSE_FILE.touch()
        if not wait_until(lambda: not is_running(), 60):
            raise StartupError(f"Job Hunter does not close. Check {LOG}")
        wait_until(lambda: not is_window_open(), 15)  # on Windows, it holds program files
    # Whichever copy was running removes its own file; this one is only left over after a timeout.
    LEGACY_CLOSE_FILE.unlink(missing_ok=True)
    print("Job Hunter closed.")


def import_data(folder: str, replace: bool) -> None:
    if is_running():
        raise StartupError("Close Job Hunter before importing data.")
    total, previous = copy_data(Path(folder), DATA, replace)
    print(f"Data imported: {total} files in {DATA}")
    if previous:
        print(f"The data that was there is in {previous}")


# --- The program -------------------------------------------------------------


def prepare_environment() -> None:
    """Paths that are missing depending on how the program is opened and where it is installed."""
    # The desktop menu does not always read the terminal configuration, which is where the
    # folders holding Claude Code and Codex are usually added.
    home = Path.home()
    usual = [home / ".local/bin", home / ".npm-global/bin", home / ".bun/bin", home / ".local/share/mise/shims", home / ".volta/bin"]
    usual += sorted(home.glob(".nvm/versions/node/*/bin"), reverse=True)
    if WINDOWS:
        usual = [
            home / ".local/bin",
            Path(os.environ["LOCALAPPDATA"]) / "Microsoft/WinGet/Links",
            Path(os.environ["APPDATA"]) / "npm",
        ]
    elif sys.platform == "darwin":
        usual += [Path("/opt/homebrew/bin"), Path("/usr/local/bin")]
    current = os.environ.get("PATH", "").split(os.pathsep)
    os.environ["PATH"] = os.pathsep.join(current + [str(p) for p in usual if str(p) not in current])

    if WINDOWS and "WEASYPRINT_DLL_DIRECTORIES" not in os.environ:  # Pango, bundled with the program
        if library := next((ROOT / "pango").rglob("libgobject-2.0-0.dll"), None):
            os.environ["WEASYPRINT_DLL_DIRECTORIES"] = str(library.parent)


def start_runner() -> subprocess.Popen:
    # The input stays open while this process lives: if it disappears, the runner ends.
    command = [sys.executable, str(ROOT / "runner" / "worker.py"), "--with-parent"]
    return subprocess.Popen(command, stdin=subprocess.PIPE, **own_process_group())


def serve() -> int:
    """Web app and runner until a close is requested. Started by `open`, with its output in the log."""
    with open(LOCK, "a") as lock:
        if not wait_until(lambda: try_lock(lock), 3):
            print("Job Hunter is already running.", file=sys.stderr)
            return 1
        VERSION_FILE.write_text(THIS_VERSION, "utf-8")
        prepare_environment()
        sys.path.insert(0, str(ROOT / "backend"))
        import uvicorn
        from app.main import create_app
        from app.persistence import Conflict
        from app.web import serve_web

        DATA.mkdir(mode=0o700, parents=True, exist_ok=True)

        def import_here(folder: Path) -> None:
            try:
                copy_data(folder, DATA)
            except (StartupError, OSError) as exc:
                raise Conflict(str(exc)) from exc

        app = create_app(DATA, ensure_token(), PORT, import_here, webbrowser.open, desktop_alert)
        serve_web(app, web_dir())
        server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=PORT, access_log=False))
        # Outside the main thread uvicorn does not catch signals: the shutdown order is decided here.
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        if not wait_until(lambda: server.started or not thread.is_alive(), 30) or not server.started:
            return 1

        shutdown = threading.Event()
        for sig in (signal.SIGTERM, signal.SIGINT):
            signal.signal(sig, lambda *_: shutdown.set())
        runner = start_runner()
        try:
            while thread.is_alive() and not shutdown.wait(0.5) and not CLOSE_FILE.exists() and not LEGACY_CLOSE_FILE.exists():
                if runner.poll() is not None:
                    print(f"The runner exited with code {runner.returncode}. Starting it again.", flush=True)
                    shutdown.wait(5)
                    runner = start_runner()
        finally:
            # Runner first: it still needs the web app to report that the work is interrupted.
            STOP_FILE.touch()
            try:
                runner.wait(timeout=30)
            except subprocess.TimeoutExpired:
                kill_tree(runner)
            server.should_exit = True
            thread.join(timeout=10)
            CLOSE_FILE.unlink(missing_ok=True)
            LEGACY_CLOSE_FILE.unlink(missing_ok=True)
            STOP_FILE.unlink(missing_ok=True)
    return 0


def notify(message: str) -> None:
    """Desktop notification. Not needed on Windows: nothing has to be installed on first launch."""
    if program := shutil.which("notify-send"):
        subprocess.run([program, "--icon=job-hunter", "--app-name=Job Hunter", "Job Hunter", message], check=False)


def desktop_alert(kind: str, text: str) -> None:
    """Native notification for an app alert. Runs in a thread: it must never block the request."""
    threading.Thread(target=_show_alert, args=(text,), daemon=True).start()


def _show_alert(text: str) -> None:
    try:
        if WINDOWS:
            _windows_toast(text)
        elif sys.platform == "darwin":
            script = "on run argv\ndisplay notification (item 1 of argv) with title \"Job Hunter\"\nend run"
            subprocess.run(["osascript", "-e", script, text], check=False, timeout=15)
        else:
            notify(text)
    except Exception as exc:  # noqa: BLE001 - a notification must never break the app
        print(f"The notification could not be shown: {exc}", flush=True)


# The installer registers this identifier (HKCU\Software\Classes\AppUserModelId): Windows needs it to show toasts of a desktop app.
APP_USER_MODEL_ID = "JobHunter.App"

TOAST_SCRIPT = r"""
$Text = $env:JOB_HUNTER_TOAST_TEXT
$AppId = $env:JOB_HUNTER_TOAST_APP
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null
$xml = New-Object Windows.Data.Xml.Dom.XmlDocument
$xml.LoadXml('<toast><visual><binding template="ToastGeneric"><text></text><text></text></binding></visual></toast>')
$nodes = $xml.GetElementsByTagName('text')
$nodes.Item(0).AppendChild($xml.CreateTextNode('Job Hunter')) | Out-Null
$nodes.Item(1).AppendChild($xml.CreateTextNode($Text)) | Out-Null
$toast = [Windows.UI.Notifications.ToastNotification]::new($xml)
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($AppId).Show($toast)
"""


def _windows_toast(text: str) -> None:
    import ctypes

    # The text goes in the environment, never inside the script: nothing in it can be run.
    command = ["powershell.exe", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-Command", TOAST_SCRIPT]
    env = os.environ | {"JOB_HUNTER_TOAST_TEXT": text, "JOB_HUNTER_TOAST_APP": APP_USER_MODEL_ID}
    result = subprocess.run(command, check=False, timeout=20, capture_output=True, env=env,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.returncode != 0:  # no toast support (old Windows, blocked PowerShell): non-blocking message box
        threading.Thread(
            target=lambda: ctypes.windll.user32.MessageBoxW(None, text, "Job Hunter", 0x40), daemon=True
        ).start()


def warn(message: str, desktop: bool) -> None:
    """Show the error also when opened from a menu shortcut, which has no terminal."""
    if desktop and WINDOWS:
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, message, "Job Hunter", 0x10)
    elif desktop:
        notify(message)
    if sys.stderr:
        print(f"ERROR: {message}", file=sys.stderr)


def main() -> int:
    if sys.stdout and sys.stderr:
        utf8_output()
    else:  # pythonw.exe, without a terminal
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    command, *options = sys.argv[1:] or ["open"]
    if desktop := "--desktop" in options:
        options.remove("--desktop")
    try:
        if command == "open" and options in ([], ["--browser"], ["--no-browser"]):
            open_app({"--browser": "browser", "--no-browser": ""}.get("".join(options), "window"), desktop)
        elif command == "close" and not options:
            close_app()
            if desktop:
                notify("Job Hunter is closed.")
        elif command == "import" and options and set(options[1:]) <= {"--replace"}:
            import_data(options[0], replace=len(options) > 1)
        elif command == "window" and not options:
            window()
        elif command == "serve" and not options:
            return serve()
        else:
            print(__doc__)
            return 2
    except StartupError as exc:
        warn(str(exc), desktop)
        return 1
    except OSError as exc:
        warn(f"The operation could not be completed: {exc}", desktop)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
