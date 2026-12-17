"""Muestra la aplicación en su propia ventana, con el motor de un navegador ya instalado.

Usa un perfil aparte: así la ventana no se mezcla con el navegador de la persona y se sabe cuándo se cierra.
"""

import os
import shutil
import subprocess
from pathlib import Path

from sistema import RUNTIME, WINDOWS, bloquear, grupo_propio

CANDADO_VENTANA = RUNTIME / "ventana.lock"
LINUX = (
    "google-chrome-stable", "google-chrome", "chromium", "chromium-browser",
    "brave", "brave-browser", "microsoft-edge-stable", "microsoft-edge",
)  # fmt: skip
EN_WINDOWS = ("Google/Chrome/Application/chrome.exe", "Microsoft/Edge/Application/msedge.exe")
EN_MAC = ("Google Chrome", "Microsoft Edge", "Chromium", "Brave Browser")


def motor() -> str | None:
    """Navegador que puede abrir una ventana sin pestañas. Firefox no lo permite."""
    if indicado := os.environ.get("JOB_HUNTER_NAVEGADOR"):
        return indicado
    if WINDOWS:
        carpetas = [os.environ.get(v) for v in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")]
        candidatos = [Path(c) / programa for programa in EN_WINDOWS for c in carpetas if c]
    else:
        candidatos = [Path(f"/Applications/{n}.app/Contents/MacOS/{n}") for n in EN_MAC]
    return next((str(c) for c in candidatos if c.is_file()), None) or next(filter(None, map(shutil.which, LINUX)), None)


def abrir_ventana(programa: str, url: str) -> subprocess.Popen:
    perfil = RUNTIME / "ventana"
    if os.path.realpath(programa).startswith(("/snap/", "/usr/bin/snap")):  # no puede usar carpetas ocultas
        perfil = Path.home() / "snap/chromium/common/job-hunter"
    return subprocess.Popen(
        [
            programa, f"--app={url}/?ventana", f"--user-data-dir={perfil}", "--window-size=1320,900", "--class=job-hunter",
            "--no-first-run", "--no-default-browser-check", "--disable-search-engine-choice-screen",
            "--hide-crash-restore-bubble", "--disable-sync", "--disable-features=Translate",
        ],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **grupo_propio(),
    )  # fmt: skip


def ventana_abierta() -> bool:
    if not CANDADO_VENTANA.exists():
        return False
    with open(CANDADO_VENTANA, "a") as archivo:
        return not bloquear(archivo)
