#!/usr/bin/env python3
"""Arranca y detiene la versión con Docker: los contenedores y el ejecutor local.

    python3 job_hunter.py iniciar
    python3 job_hunter.py detener

Solo usa la biblioteca estándar. Las dependencias del ejecutor se instalan en .runtime/venv.
"""

import os
import secrets
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "runner"))

from sistema import DATA, PARADA, RUNTIME, WINDOWS, ejecutor_en_marcha, es_root, salida_utf8  # noqa: E402

URL = "http://localhost:3000"
REGISTRO = RUNTIME / "worker.log"


def salir(mensaje: str) -> None:
    sys.exit(f"ERROR: {mensaje}")


def compose(*argumentos: str) -> None:
    entorno = dict(os.environ)
    if hasattr(os, "getuid"):  # los archivos de data/ siguen siendo tuyos
        entorno |= {"HOST_UID": str(os.getuid()), "HOST_GID": str(os.getgid())}
    if subprocess.run(["docker", "compose", *argumentos], cwd=ROOT, env=entorno, check=False).returncode:
        salir("Docker Compose ha fallado. Comprueba que Docker esté en marcha.")


def python_del_ejecutor() -> Path:
    """Entorno propio con las dependencias del ejecutor. Se actualiza si cambian."""
    requisitos = ROOT / "runner" / "requirements.txt"
    entorno = RUNTIME / "venv"
    python = entorno / ("Scripts/python.exe" if WINDOWS else "bin/python")
    marca = entorno / "instalado.txt"
    version = f"{sys.version}\n{requisitos.read_text('utf-8')}"
    if python.exists() and marca.exists() and marca.read_text("utf-8") == version:
        return python
    print("Instalando las dependencias del ejecutor…")
    try:
        venv.create(entorno, clear=True, with_pip=True)
    except (OSError, subprocess.CalledProcessError):
        salir("No se pudo crear el entorno de Python. En Debian y Ubuntu, instala el paquete python3-venv.")
    orden = [str(python), "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "-r", str(requisitos)]
    if subprocess.run(orden, check=False).returncode:
        salir("No se pudieron instalar las dependencias del ejecutor.")
    marca.write_text(version, "utf-8")
    return python


def responde() -> bool:
    try:
        with urllib.request.urlopen(f"{URL}/api/health", timeout=3):
            return True
    except (urllib.error.URLError, OSError):
        return False


def esperar(condicion, segundos: int) -> bool:
    limite = time.monotonic() + segundos
    while not condicion():
        if time.monotonic() > limite:
            return False
        time.sleep(0.5)
    return True


def lanzar_ejecutor(python: Path) -> None:
    if ejecutor_en_marcha():
        print("El ejecutor local ya estaba en marcha.")
        return
    if WINDOWS:
        aparte = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW}
    else:
        aparte = {"start_new_session": True}
    with open(REGISTRO, "ab") as registro:
        proceso = subprocess.Popen(
            [str(python), str(ROOT / "runner" / "worker.py")],
            stdin=subprocess.DEVNULL, stdout=registro, stderr=registro, **aparte,
        )  # fmt: skip
    if not esperar(lambda: proceso.poll() is not None or ejecutor_en_marcha(), 15) or proceso.poll() is not None:
        salir(f"El ejecutor local no arrancó. Revisa {REGISTRO}")


def iniciar() -> None:
    if es_root():
        salir("Utiliza tu usuario normal, sin sudo.")
    if not shutil.which("docker"):
        salir("Falta Docker en el sistema.")
    if not shutil.which("claude") and not shutil.which("codex"):
        print("Aviso: no se encuentra ni 'claude' ni 'codex'; las búsquedas fallarán.", file=sys.stderr)
    DATA.mkdir(exist_ok=True)
    RUNTIME.mkdir(mode=0o700, exist_ok=True)
    token = RUNTIME / "runner-token"
    if not token.exists() or not token.stat().st_size:
        with open(os.open(token, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as archivo:
            archivo.write(secrets.token_hex(32) + "\n")

    python = python_del_ejecutor()
    compose("up", "--build", "--detach")
    print("Esperando al backend…")
    if not esperar(responde, 60):
        salir("El backend no responde. Revisa: docker compose logs")
    lanzar_ejecutor(python)
    print(f"\nJob Hunter disponible en {URL}")


def detener() -> None:
    if ejecutor_en_marcha():
        PARADA.touch()
        if not esperar(lambda: not ejecutor_en_marcha(), 45):
            salir(f"El ejecutor local no se detiene. Revisa {REGISTRO}")
    compose("down")
    print("Job Hunter detenido.")


if __name__ == "__main__":
    salida_utf8()
    ordenes = {"iniciar": iniciar, "detener": detener}
    if len(sys.argv) != 2 or sys.argv[1] not in ordenes:
        sys.exit(__doc__)
    ordenes[sys.argv[1]]()
