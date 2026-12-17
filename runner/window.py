"""Shows the application in its own window, using the engine of an installed browser.

It uses a separate profile so the window does not mix with the user's browser and its closing can be detected.
"""

import os
import shutil
import subprocess
from pathlib import Path

from system import RUNTIME, WINDOWS, own_process_group, try_lock

WINDOW_LOCK = RUNTIME / "window.lock"
LINUX = (
    "google-chrome-stable", "google-chrome", "chromium", "chromium-browser",
    "brave", "brave-browser", "microsoft-edge-stable", "microsoft-edge",
)  # fmt: skip
ON_WINDOWS = ("Google/Chrome/Application/chrome.exe", "Microsoft/Edge/Application/msedge.exe")
ON_MAC = ("Google Chrome", "Microsoft Edge", "Chromium", "Brave Browser")


def find_browser() -> str | None:
    """Browser that can open a window without tabs. Firefox cannot."""
    if chosen := os.environ.get("JOB_HUNTER_BROWSER"):
        return chosen
    if WINDOWS:
        folders = [os.environ.get(v) for v in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")]
        candidates = [Path(c) / executable for executable in ON_WINDOWS for c in folders if c]
    else:
        candidates = [Path(f"/Applications/{n}.app/Contents/MacOS/{n}") for n in ON_MAC]
    return next((str(c) for c in candidates if c.is_file()), None) or next(filter(None, map(shutil.which, LINUX)), None)


def open_window(executable: str, url: str) -> subprocess.Popen:
    profile = RUNTIME / "window-profile"
    if os.path.realpath(executable).startswith(("/snap/", "/usr/bin/snap")):  # cannot use hidden folders
        profile = Path.home() / "snap/chromium/common/job-hunter"
    return subprocess.Popen(
        [
            executable, f"--app={url}/?window", f"--user-data-dir={profile}", "--window-size=1320,900", "--class=job-hunter",
            "--no-first-run", "--no-default-browser-check", "--disable-search-engine-choice-screen",
            "--hide-crash-restore-bubble", "--disable-sync", "--disable-features=Translate",
        ],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **own_process_group(),
    )  # fmt: skip


def is_window_open() -> bool:
    if not WINDOW_LOCK.exists():
        return False
    with open(WINDOW_LOCK, "a") as file:
        return not try_lock(file)
