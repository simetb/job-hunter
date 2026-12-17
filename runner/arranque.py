"""Lo que comparten los arranques con y sin Docker. Solo usa la biblioteca estándar."""

import os
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path

from sistema import RUNTIME, WINDOWS


class ErrorDeArranque(Exception):
    """No se puede continuar. El mensaje se muestra a la persona."""


def esperar(condicion: Callable[[], object], segundos: float) -> bool:
    limite = time.monotonic() + segundos
    while not condicion():
        if time.monotonic() > limite:
            return False
        time.sleep(0.3)
    return True


def responde(url: str) -> bool:
    try:
        with urllib.request.urlopen(f"{url}/api/health", timeout=3):
            return True
    except (urllib.error.URLError, OSError):
        return False


def preparar_token() -> str:
    """Token con el que se autentica el ejecutor. Se crea la primera vez."""
    RUNTIME.mkdir(mode=0o700, parents=True, exist_ok=True)
    ruta = RUNTIME / "runner-token"
    if not ruta.exists() or not ruta.stat().st_size:
        with open(os.open(ruta, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as archivo:
            archivo.write(secrets.token_hex(32) + "\n")
    return ruta.read_text("utf-8").strip()


def python_con(*requisitos: Path) -> Path:
    """Entorno propio con esas dependencias. Se actualiza si cambian."""
    entorno = RUNTIME / "venv"
    python = entorno / ("Scripts/python.exe" if WINDOWS else "bin/python")
    marca = entorno / "instalado.txt"
    version = "\n".join([sys.version, *(r.read_text("utf-8") for r in requisitos)])
    if python.exists() and marca.exists() and marca.read_text("utf-8") == version:
        return python
    import venv  # no está en el Python del instalador de Windows, que ya trae las dependencias

    print("Instalando las dependencias…")
    try:
        venv.create(entorno, clear=True, with_pip=True)
    except (OSError, subprocess.CalledProcessError) as exc:
        raise ErrorDeArranque(
            "No se pudo crear el entorno de Python. En Debian y Ubuntu, instala el paquete python3-venv."
        ) from exc
    orden = [str(python), "-m", "pip", "install", "--quiet", "--disable-pip-version-check"]
    for requisito in requisitos:
        orden += ["-r", str(requisito)]
    if subprocess.run(orden, check=False).returncode:
        raise ErrorDeArranque("No se pudieron instalar las dependencias. Comprueba la conexión a internet.")
    marca.write_text(version, "utf-8")
    return python


def lanzar_aparte(orden: list[str], registro: Path, entorno: dict[str, str] | None = None) -> subprocess.Popen:
    """Proceso que sigue en marcha al cerrar la ventana desde la que se lanza."""
    if WINDOWS:
        aparte = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW}
    else:
        aparte = {"start_new_session": True}
    with open(registro, "ab") as salida:
        return subprocess.Popen(
            orden, stdin=subprocess.DEVNULL, stdout=salida, stderr=salida, env=entorno, **aparte
        )
