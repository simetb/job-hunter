#!/usr/bin/env python3
"""Ejecutor local: consulta al backend y lanza `agente.py` para cada trabajo.

Se ejecuta con el usuario normal del anfitrión.
"""

import json
import os
import queue
import re
import signal
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

from sistema import CANDADO, PARADA, ROOT, RUNTIME, bloquear, es_root, grupo_propio, matar_arbol, salida_utf8

AGENTE = [sys.executable, str(ROOT / "runner" / "agente.py")]
API = os.environ.get("JOB_HUNTER_API", "http://127.0.0.1:3000/api/runner")
TIMEOUT_S = int(os.environ.get("JOB_HUNTER_TIMEOUT", "1800"))
PROVEEDORES = ("claude", "codex", "api")
INTERVALO_S = 2
MARCA_FILTRANDO = "FASE: FILTRANDO"
MARCA_RESULTADO = "RESULTADO: "


class Cancelada(Exception):
    """El backend ya no considera activo el trabajo."""


class Detenido(Exception):
    """Se ha pedido parar el ejecutor."""


def detener(*_: object) -> None:
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    raise Detenido


def log(mensaje: str) -> None:
    print(time.strftime("%Y-%m-%d %H:%M:%S"), mensaje, flush=True)


class Backend:
    def __init__(self, token: str) -> None:
        self._token = token

    def post(self, ruta: str, datos: dict | None = None) -> dict:
        peticion = urllib.request.Request(
            f"{API}/{ruta}",
            data=json.dumps(datos or {}).encode(),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {self._token}"},
        )
        try:
            with urllib.request.urlopen(peticion, timeout=10) as respuesta:
                return json.loads(respuesta.read() or b"{}")
        except urllib.error.HTTPError as exc:
            if exc.code == 409:
                raise Cancelada from exc
            raise

    def finalizar(
        self, run_id: str, error: str | None, resultado: dict | None = None, intentos: int = 15
    ) -> None:
        for _ in range(intentos):
            try:
                self.post("finish", {"id": run_id, "error": error, "resultado": resultado})
                return
            except Cancelada:
                return
            except OSError as exc:
                log(f"No se pudo comunicar el final: {exc}")
                time.sleep(INTERVALO_S)


def leer_salida(proceso: subprocess.Popen, lineas: queue.Queue) -> None:
    for linea in proceso.stdout:  # type: ignore[union-attr]
        linea = linea.rstrip("\n")
        # El resultado va completo; el resto son líneas de registro.
        lineas.put(linea if linea.startswith(MARCA_RESULTADO) else linea[:4000])


def vaciar(lineas: queue.Queue, maximo: int = 200) -> list[str]:
    lote: list[str] = []
    while len(lote) < maximo:
        try:
            lote.append(lineas.get_nowait())
        except queue.Empty:
            break
    return lote


def comprobar_parada() -> None:
    if PARADA.exists():
        raise Detenido


def orden(trabajo: dict) -> list[str]:
    """Traduce un trabajo a una de las órdenes permitidas."""
    modelo = trabajo["modelo"]
    if not re.fullmatch(r"([A-Za-z0-9@][A-Za-z0-9._:/@\[\]-]{0,119})?", modelo):
        raise ValueError("Modelo no admitido")
    if trabajo["tipo"] == "busqueda" and trabajo["proveedor"] in PROVEEDORES:
        return [*AGENTE, "buscar", trabajo["proveedor"], modelo]
    if trabajo["tipo"] == "candidatura" and re.fullmatch(r"[0-9]{6,20}|[0-9a-f]{16}", trabajo["id"]):
        return [*AGENTE, "candidatura", trabajo["id"], modelo]
    if (
        trabajo["tipo"] == "tarea"
        and trabajo["proveedor"] in PROVEEDORES
        and re.fullmatch(r"[0-9a-f]{32}", trabajo["id"])
    ):
        return [*AGENTE, "tarea", trabajo["proveedor"], trabajo["id"], modelo]
    raise ValueError("Trabajo no admitido")


def ejecutar(backend: Backend, trabajo: dict) -> tuple[str | None, dict | None]:
    """Ejecuta el trabajo. Devuelve el error, o None, y el resultado que informa el agente."""
    run_id = trabajo["id"]
    proceso = subprocess.Popen(
        orden(trabajo),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        **grupo_propio(),
    )
    lineas: queue.Queue = queue.Queue()
    lector = threading.Thread(target=leer_salida, args=(proceso, lineas), daemon=True)
    lector.start()
    limite = time.monotonic() + TIMEOUT_S
    pendientes: list[str] = []
    error: str | None = None
    resultado: dict | None = None

    try:
        while True:
            terminado = not lector.is_alive()
            for linea in vaciar(lineas):
                if linea.startswith(MARCA_RESULTADO):
                    resultado = json.loads(linea.removeprefix(MARCA_RESULTADO))
                    continue
                if linea.startswith("ERROR: "):
                    error = linea.removeprefix("ERROR: ")
                pendientes.append(linea)
            filtrando = any(MARCA_FILTRANDO in linea for linea in pendientes)
            try:
                # Sin líneas nuevas sirve de latido.
                backend.post(
                    "events",
                    {"id": run_id, "lineas": pendientes[:500], "filtrando": filtrando},
                )
                pendientes = pendientes[500:]
            except OSError as exc:
                log(f"Backend no disponible: {exc}")
            if terminado and lineas.empty() and not pendientes:
                break
            if time.monotonic() > limite:
                return f"Se superó el límite de {TIMEOUT_S // 60} minutos.", None
            comprobar_parada()
            time.sleep(1)
        codigo = proceso.wait()
    finally:
        matar_arbol(proceso)

    if codigo != 0:
        return error or f"El agente terminó con código {codigo}.", None
    return None, resultado


def vigilar_padre() -> None:
    """La entrada se cierra cuando desaparece el programa que lanzó el ejecutor, aunque sea de golpe."""
    os.read(0, 1)  # sin el búfer de sys.stdin, que bloquearía la salida de Python
    PARADA.touch()


def main() -> int:
    salida_utf8()
    if es_root():
        print("El ejecutor no debe iniciarse como root.", file=sys.stderr)
        return 1
    with open(CANDADO, "a") as candado:
        if not bloquear(candado):
            print("Ya hay un ejecutor en marcha.", file=sys.stderr)
            return 1
        PARADA.unlink(missing_ok=True)
        if "--con-padre" in sys.argv:
            threading.Thread(target=vigilar_padre, daemon=True).start()

        backend = Backend((RUNTIME / "runner-token").read_text("utf-8").strip())
        signal.signal(signal.SIGTERM, detener)
        signal.signal(signal.SIGINT, detener)
        log("Ejecutor iniciado")
        run_id: str | None = None
        try:
            while True:
                run_id = None
                try:
                    trabajo = backend.post("claim").get("trabajo")
                except (OSError, ValueError) as exc:
                    log(f"Backend no disponible: {exc}")
                    trabajo = None
                if trabajo:
                    run_id = trabajo["id"]
                    resultado = None
                    log(f"Trabajo {trabajo['tipo']} {run_id}")
                    try:
                        error, resultado = ejecutar(backend, trabajo)
                    except Cancelada:
                        log("Trabajo cancelado por el backend")
                        continue
                    except (OSError, ValueError) as exc:
                        error = f"No se pudo ejecutar el trabajo: {exc}"
                    log(f"Trabajo terminado: {error or 'correcto'}")
                    backend.finalizar(run_id, error, resultado)
                comprobar_parada()
                time.sleep(INTERVALO_S)
        except Detenido:
            if run_id:
                backend.finalizar(run_id, "El ejecutor local se detuvo.", intentos=1)
            PARADA.unlink(missing_ok=True)
            log("Ejecutor detenido")
    return 0


if __name__ == "__main__":
    sys.exit(main())
