#!/usr/bin/env python3
"""Arranca y detiene la versión con Docker: los contenedores y el ejecutor local.

    python3 job_hunter.py iniciar
    python3 job_hunter.py detener

Solo usa la biblioteca estándar. Las dependencias del ejecutor se instalan en .runtime/venv.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "runner"))

from arranque import ErrorDeArranque, esperar, lanzar_aparte, preparar_token, python_con, responde  # noqa: E402
from sistema import DATA, PARADA, RUNTIME, ejecutor_en_marcha, es_root, salida_utf8  # noqa: E402

URL = "http://jobhunter.localhost:3000"  # la que se abre en el navegador
LOCAL = "http://127.0.0.1:3000"
REGISTRO = RUNTIME / "worker.log"


def compose(*argumentos: str) -> None:
    entorno = dict(os.environ)
    if hasattr(os, "getuid"):  # los archivos de data/ siguen siendo tuyos
        entorno |= {"HOST_UID": str(os.getuid()), "HOST_GID": str(os.getgid())}
    if subprocess.run(["docker", "compose", *argumentos], cwd=ROOT, env=entorno, check=False).returncode:
        raise ErrorDeArranque("Docker Compose ha fallado. Comprueba que Docker esté en marcha.")


def lanzar_ejecutor(python: Path) -> None:
    if ejecutor_en_marcha():
        print("El ejecutor local ya estaba en marcha.")
        return
    proceso = lanzar_aparte([str(python), str(ROOT / "runner" / "worker.py")], REGISTRO)
    if not esperar(lambda: proceso.poll() is not None or ejecutor_en_marcha(), 15) or proceso.poll() is not None:
        raise ErrorDeArranque(f"El ejecutor local no arrancó. Revisa {REGISTRO}")


def iniciar() -> None:
    if es_root():
        raise ErrorDeArranque("Utiliza tu usuario normal, sin sudo.")
    if not shutil.which("docker"):
        raise ErrorDeArranque("Falta Docker en el sistema.")
    if not shutil.which("claude") and not shutil.which("codex"):
        print("Aviso: no se encuentra ni 'claude' ni 'codex'. Necesitarás una IA externa por API.", file=sys.stderr)
    DATA.mkdir(exist_ok=True)
    preparar_token()
    python = python_con(ROOT / "runner" / "requirements.txt")
    compose("up", "--build", "--detach")
    print("Esperando al backend…")
    if not esperar(lambda: responde(LOCAL), 60):
        raise ErrorDeArranque("El backend no responde. Revisa: docker compose logs")
    lanzar_ejecutor(python)
    print(f"\nJob Hunter disponible en {URL}")


def detener() -> None:
    if ejecutor_en_marcha():
        PARADA.touch()
        if not esperar(lambda: not ejecutor_en_marcha(), 45):
            raise ErrorDeArranque(f"El ejecutor local no se detiene. Revisa {REGISTRO}")
    compose("down")
    print("Job Hunter detenido.")


if __name__ == "__main__":
    salida_utf8()
    ordenes = {"iniciar": iniciar, "detener": detener}
    if len(sys.argv) != 2 or sys.argv[1] not in ordenes:
        sys.exit(__doc__)
    try:
        ordenes[sys.argv[1]]()
    except ErrorDeArranque as exc:
        sys.exit(f"ERROR: {exc}")
