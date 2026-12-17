"""Lo que cambia entre Linux, macOS y Windows: bloqueos, procesos y rutas."""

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

CANDADO = RUNTIME / "worker.lock"
# Su existencia pide al ejecutor que se detenga: Windows no permite avisar con una señal.
PARADA = RUNTIME / "detener"


def salida_utf8() -> None:
    """Windows usa otra codificación cuando la salida no es una consola."""
    for flujo in (sys.stdout, sys.stderr):
        flujo.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)  # type: ignore[union-attr]


def es_root() -> bool:
    return hasattr(os, "geteuid") and os.geteuid() == 0


def bloquear(archivo: IO) -> bool:
    """Bloqueo exclusivo sin espera. Lo libera el sistema aunque el proceso muera."""
    try:
        if WINDOWS:
            import msvcrt

            archivo.seek(0)
            msvcrt.locking(archivo.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(archivo, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    return True


def ejecutor_en_marcha() -> bool:
    if not CANDADO.exists():
        return False
    with open(CANDADO, "a") as archivo:
        return not bloquear(archivo)


def grupo_propio() -> dict:
    """Argumentos de Popen para poder terminar después el proceso y todos sus hijos."""
    if WINDOWS:
        return {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW}
    return {"start_new_session": True}


def matar_arbol(proceso: subprocess.Popen) -> None:
    """Termina un proceso creado con `grupo_propio` y todos sus hijos."""
    if WINDOWS:
        if proceso.poll() is None:
            subprocess.run(
                ["taskkill", "/T", "/F", "/PID", str(proceso.pid)], capture_output=True, check=False
            )
            proceso.wait(timeout=10)
        return
    for senal in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(proceso.pid, senal)
        except ProcessLookupError:
            return
        try:
            proceso.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass
