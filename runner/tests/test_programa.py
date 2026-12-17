"""El programa sin Docker, en un puerto y una carpeta temporales."""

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

from arranque import ErrorDeArranque, esperar  # noqa: E402
from importar import importar  # noqa: E402
from sistema import bloquear  # noqa: E402


@pytest.fixture
def programa(tmp_path):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        puerto = s.getsockname()[1]
    web = tmp_path / "web"
    web.mkdir()
    (web / "index.html").write_text("<title>Job Hunter</title>", "utf-8")
    casa = tmp_path / "Íñigo Peña"
    entorno = {k: v for k, v in os.environ.items() if not k.startswith("JOB_HUNTER_")}
    entorno |= {"JOB_HUNTER_HOME": str(casa), "JOB_HUNTER_PUERTO": str(puerto), "JOB_HUNTER_WEB": str(web)}

    def ejecutar(*argumentos):
        # A un archivo: el programa que queda en marcha no debe retener la lectura de la salida.
        with open(tmp_path / "salida.txt", "w+", encoding="utf-8") as salida:
            orden = [sys.executable, str(ROOT / "programa.py"), *argumentos]
            codigo = subprocess.run(orden, env=entorno, stdout=salida, stderr=salida, timeout=90).returncode
            salida.seek(0)
            return codigo, salida.read()

    ejecutar.entorno = entorno
    ejecutar.casa, ejecutar.url, ejecutar.puerto = casa, f"http://localhost:{puerto}", puerto
    yield ejecutar
    ejecutar("cerrar")


def pedir(url):
    with urllib.request.urlopen(url, timeout=5) as r:
        return r.read().decode()


def bloqueado(ruta):
    with open(ruta, "a") as archivo:
        return not bloquear(archivo)


def test_abrir_y_cerrar(programa):
    codigo, salida = programa("abrir", "--sin-navegador")
    assert codigo == 0, salida + (programa.casa / "runtime/programa.log").read_text("utf-8")
    assert "Job Hunter</title>" in pedir(programa.url)
    conectado = lambda: json.loads(pedir(f"{programa.url}/api/search"))["ejecutor_conectado"]  # noqa: E731
    assert esperar(conectado, 20)
    assert (programa.casa / "data/preferences.json").exists()
    assert programa("abrir", "--sin-navegador")[0] == 0  # ya estaba abierto
    codigo, salida = programa("importar", str(programa.casa))
    assert codigo == 1 and "Cierra Job Hunter" in salida

    assert programa("cerrar")[0] == 0
    assert not bloqueado(programa.casa / "runtime/worker.lock")
    with pytest.raises(OSError):
        pedir(programa.url)


def test_tras_actualizar_se_reinicia(programa):
    assert programa("abrir", "--sin-navegador")[0] == 0
    marca = programa.casa / "runtime/version"
    actual = marca.read_text("utf-8")
    codigo, salida = programa("abrir", "--sin-navegador")
    assert codigo == 0 and "cerrado" not in salida
    marca.write_text("0.0.1 /otra", "utf-8")
    codigo, salida = programa("abrir", "--sin-navegador")
    assert codigo == 0 and "cerrado" in salida and marca.read_text("utf-8") == actual


@pytest.mark.skipif(sys.platform == "win32", reason="el navegador simulado es un script")
def test_ventana_propia(programa, tmp_path):
    """Al cerrar la ventana se cierra el programa, y al revés."""
    falso = tmp_path / "navegador"
    falso.write_text(f"#!/bin/sh\necho $$ \"$@\" >> {tmp_path}/ventanas\nexec sleep 60\n")
    falso.chmod(0o755)
    programa.entorno["JOB_HUNTER_NAVEGADOR"] = str(falso)
    candado = programa.casa / "runtime/ventana.lock"
    abiertas = lambda: (tmp_path / "ventanas").read_text().splitlines() if (tmp_path / "ventanas").exists() else []  # noqa: E731

    assert programa("abrir")[0] == 0
    assert esperar(lambda: len(abiertas()) == 1, 10)
    pid, primero, *_ = abiertas()[0].split()
    assert primero == f"--app=http://jobhunter.localhost:{programa.puerto}/?ventana"
    os.kill(int(pid), signal.SIGTERM)
    assert esperar(lambda: not bloqueado(programa.casa / "runtime/programa.lock"), 20)

    assert programa("abrir")[0] == 0
    assert esperar(lambda: len(abiertas()) == 2 and bloqueado(candado), 10)
    assert programa("cerrar")[0] == 0
    assert not bloqueado(candado)
    with pytest.raises(OSError):
        os.kill(int(abiertas()[1].split()[0]), 0)


def test_si_el_programa_muere_el_ejecutor_termina(programa):
    assert programa("abrir", "--sin-navegador")[0] == 0
    candado = programa.casa / "runtime/worker.lock"
    assert esperar(lambda: candado.exists() and bloqueado(candado), 20)
    if sys.platform == "win32":
        orden = "Get-CimInstance Win32_Process | Where-Object CommandLine -like '*programa.py* servir' | ForEach-Object ProcessId"
        pids = subprocess.run(["powershell", "-NoProfile", "-Command", orden], capture_output=True, text=True).stdout
        for pid in pids.split():
            subprocess.run(["taskkill", "/F", "/PID", pid], capture_output=True)
    else:
        for proceso in Path("/proc").glob("[0-9]*"):
            try:
                datos = (proceso / "environ").read_bytes(), (proceso / "cmdline").read_bytes()
            except OSError:
                continue
            if str(programa.casa).encode() in datos[0] and b"servir" in datos[1]:
                os.kill(int(proceso.name), signal.SIGKILL)
    assert esperar(lambda: not bloqueado(programa.casa / "runtime/programa.lock"), 10)
    assert esperar(lambda: not bloqueado(candado), 20)
    time.sleep(1)
    assert programa("abrir", "--sin-navegador")[0] == 0


def test_puerto_ocupado(programa):
    with socket.socket() as s:
        s.bind(("127.0.0.1", programa.puerto))
        s.listen()
        codigo, salida = programa("abrir", "--sin-navegador")
    assert codigo == 1 and "Otro programa utiliza el puerto" in salida


@pytest.fixture
def otra(tmp_path):
    datos = tmp_path / "otra/data"
    (datos / "cvs").mkdir(parents=True)
    (datos / "profile.md").write_text("# Íñigo", "utf-8")
    (datos / "preferences.json").write_text("{}", "utf-8")
    (datos / "run.json").write_text('{"estado": "completado"}', "utf-8")
    (datos / "cvs" / "a.pdf").write_bytes(b"%PDF-")
    (datos / "ajeno.txt").write_text("no se copia", "utf-8")
    return datos


def test_importar(otra, tmp_path):
    destino = tmp_path / "casa/data"
    assert importar(otra.parent, destino) == (4, None)
    assert (destino / "profile.md").read_text("utf-8") == "# Íñigo" and (destino / "cvs/a.pdf").exists()
    assert not (destino / "ajeno.txt").exists()

    with pytest.raises(ErrorDeArranque, match="ya tiene datos"):
        importar(otra, destino)
    (destino / "profile.md").write_text("propio", "utf-8")
    _, anterior = importar(otra, destino, sustituir=True)
    assert (anterior / "profile.md").read_text("utf-8") == "propio"
    assert (destino / "profile.md").read_text("utf-8") == "# Íñigo"
    assert sorted(p.name for p in destino.parent.iterdir()) == ["data", anterior.name]


@pytest.mark.parametrize(
    ("archivo", "contenido", "error"),
    [("run.json", '{"estado": "buscando"}', "trabajos en marcha"), ("tasks.json", "[{", "está dañado")],
)
def test_no_se_importa_a_medias(otra, tmp_path, archivo, contenido, error):
    (otra / archivo).write_text(contenido, "utf-8")
    with pytest.raises(ErrorDeArranque, match=error):
        importar(otra, tmp_path / "casa/data")
    assert not (tmp_path / "casa/data").exists()
    with pytest.raises(ErrorDeArranque, match="No hay datos"):
        importar(tmp_path / "casa", tmp_path / "x")
