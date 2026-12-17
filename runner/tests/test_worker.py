"""Comprueba el ejecutor: cancelación, parada ordenada y ejecución única."""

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
# Un agente que no termina y que ha lanzado otro proceso, como las CLI reales.
AGENTE_LENTO = """
import subprocess, sys, time
hijo = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
open(sys.argv[1], "w").write(str(hijo.pid))
print("trabajando", flush=True)
time.sleep(60)
"""


def vivo(pid: int) -> bool:
    if os.name == "nt":
        orden = ["tasklist", "/FI", f"PID eq {pid}", "/NH", "/FO", "CSV"]
        return f'"{pid}"' in subprocess.run(orden, capture_output=True, text=True).stdout
    try:
        # Un proceso zombi ya ha terminado, aunque su padre no lo haya recogido.
        return Path(f"/proc/{pid}/stat").read_text().rpartition(")")[2].split()[0] != "Z"
    except FileNotFoundError:
        return False


def esperar(condicion, segundos: float = 15) -> bool:
    limite = time.monotonic() + segundos
    while time.monotonic() < limite:
        if condicion():
            return True
        time.sleep(0.1)
    return False


@pytest.fixture
def ejecutor(tmp_path):
    """Ejecutor real contra un backend falso, con un agente que no termina nunca."""
    recibido: list[tuple[str, dict]] = []
    estado = {"cancelar": False, "entregado": False}

    class Api(BaseHTTPRequestHandler):
        def do_POST(self):
            datos = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            ruta = self.path.rpartition("/")[2]
            recibido.append((ruta, datos))
            respuesta = {}
            if ruta == "claim" and not estado["entregado"]:
                estado["entregado"] = True
                respuesta = {"trabajo": {"tipo": "busqueda", "id": "a" * 32, "proveedor": "claude", "modelo": ""}}
            self.send_response(409 if ruta == "events" and estado["cancelar"] else 200)
            self.end_headers()
            self.wfile.write(json.dumps(respuesta).encode())

        def log_message(self, *_):
            pass

    servidor = HTTPServer(("127.0.0.1", 0), Api)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    (tmp_path / "runner-token").write_text("x" * 64)
    (tmp_path / "lento.py").write_text(AGENTE_LENTO)
    arranque = (
        f"import sys; sys.path.insert(0, {str(ROOT / 'runner')!r}); import worker; "
        f"worker.AGENTE = [sys.executable, {str(tmp_path / 'lento.py')!r}, {str(tmp_path / 'pid')!r}]; "
        "sys.exit(worker.main())"
    )
    entorno = os.environ | {
        "JOB_HUNTER_RUNTIME_DIR": str(tmp_path),
        "JOB_HUNTER_API": f"http://127.0.0.1:{servidor.server_port}/api/runner",
    }
    orden = [sys.executable, "-c", arranque]
    proceso = subprocess.Popen(orden, env=entorno, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8")
    assert esperar(lambda: (tmp_path / "pid").exists() and (tmp_path / "pid").read_text())
    hijo = int((tmp_path / "pid").read_text())
    yield proceso, hijo, recibido, estado, (orden, entorno)
    if proceso.poll() is None:  # parada ordenada: cierra también el agente y sus hijos
        (tmp_path / "detener").touch()
        proceso.wait(timeout=30)
    servidor.shutdown()


def test_cancelar_termina_tambien_los_procesos_hijos(ejecutor):
    proceso, hijo, _, estado, _ = ejecutor
    assert vivo(hijo)
    estado["cancelar"] = True
    assert esperar(lambda: not vivo(hijo))
    assert proceso.poll() is None  # sigue atendiendo trabajos


def test_parada_ordenada(ejecutor, tmp_path):
    proceso, hijo, recibido, _, _ = ejecutor
    (tmp_path / "detener").touch()
    assert proceso.wait(timeout=20) == 0
    assert not vivo(hijo) and not (tmp_path / "detener").exists()
    assert ("finish", {"id": "a" * 32, "error": "El ejecutor local se detuvo.", "resultado": None}) in recibido


def test_solo_hay_un_ejecutor(ejecutor):
    orden, entorno = ejecutor[4]
    r = subprocess.run(orden, env=entorno, capture_output=True, text=True, encoding="utf-8", timeout=20)
    assert r.returncode == 1 and "Ya hay un ejecutor" in r.stderr
