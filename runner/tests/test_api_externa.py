"""IA externa, con un servicio simulado en este equipo."""

import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1]))
import api
import web

AGENTE = Path(__file__).parents[1] / "agente.py"
CLAVE = "clave-secreta-de-prueba"


def mensaje(contenido="", llamadas=None, fin="stop"):
    m = {"role": "assistant", "content": contenido}
    if llamadas:
        m["tool_calls"] = [
            {"id": f"t{i}", "type": "function", "function": {"name": n, "arguments": json.dumps(a)}}
            for i, (n, a) in enumerate(llamadas)
        ]
    return 200, {"choices": [{"message": m, "finish_reason": fin}], "usage": {"prompt_tokens": 7, "completion_tokens": 2}}


@pytest.fixture
def servicio(tmp_path):
    """Responde en orden lo que haya en `respuestas` y guarda las peticiones."""
    respuestas, recibidas = [], []

    class Servicio(BaseHTTPRequestHandler):
        def do_POST(self):
            cuerpo = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            recibidas.append((self.path, self.headers.get("Authorization"), cuerpo))
            codigo, datos = respuestas.pop(0)
            self.send_response(codigo)
            if codigo == 307:
                self.send_header("Location", datos)
            self.end_headers()
            self.wfile.write(json.dumps(datos).encode())

        def log_message(self, *_):
            pass

    servidor = HTTPServer(("127.0.0.1", 0), Servicio)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    data = tmp_path / "data"
    data.mkdir()
    conexion = {"direccion": f"http://127.0.0.1:{servidor.server_port}/v1", "modelo": "casa/m:free", "clave": CLAVE}
    (data / "ia-externa.json").write_text(json.dumps(conexion))

    def ejecutar(*orden):
        r = subprocess.run(
            [sys.executable, AGENTE, *orden], capture_output=True, text=True, encoding="utf-8", timeout=30,
            env={k: os.environ[k] for k in ("HOME", "USERPROFILE", "SYSTEMROOT") if k in os.environ}
            | {"PATH": "", "JOB_HUNTER_DATA_DIR": str(data), "JOB_HUNTER_RUN_DIR": str(tmp_path / "run")},
        )  # fmt: skip
        assert CLAVE not in r.stdout + r.stderr
        return r

    def tarea(tipo, **campos):
        datos = {"id": "c" * 32, "tipo": tipo, "oferta_id": None, "cv_id": None, "oferta": None, "respuestas": []}
        (data / "tasks.json").write_text(json.dumps([datos | campos]))
        return ejecutar("tarea", "api", "c" * 32)

    ejecutar.tarea, ejecutar.respuestas, ejecutar.recibidas, ejecutar.data = tarea, respuestas, recibidas, data
    yield ejecutar
    servidor.shutdown()


def resultado(r):
    assert r.returncode == 0, r.stdout + r.stderr
    return json.loads(r.stdout.splitlines()[-1].removeprefix("RESULTADO: "))


ENTREVISTA = {"perfil": "# Ana", "preguntas": []}


def test_tarea_sin_web(servicio):
    servicio.respuestas += [mensaje(f"<think>a{{</think>```json\n{json.dumps(ENTREVISTA | {'sobra': 1})}\n```")]
    r = servicio.tarea("entrevista")
    assert resultado(r) == ENTREVISTA
    ruta, autorizacion, cuerpo = servicio.recibidas[0]
    assert ruta == "/v1/chat/completions" and autorizacion == f"Bearer {CLAVE}"
    assert cuerpo["model"] == "casa/m:free" and "tools" not in cuerpo
    assert cuerpo["response_format"]["type"] == "json_schema"
    assert "[uso] 7 tokens de entrada y 2 de salida" in r.stdout


def test_corrige_la_respuesta_y_prescinde_del_formato(servicio):
    servicio.respuestas += [
        (400, {"error": {"message": "response_format no admitido"}}),
        mensaje('{"perfil": 3}'),
        mensaje(json.dumps(ENTREVISTA)),
    ]
    assert resultado(servicio.tarea("entrevista")) == ENTREVISTA
    ultima = servicio.recibidas[-1][2]
    assert "response_format" not in ultima
    assert "respuesta.perfil debe ser string" in ultima["messages"][-1]["content"]


def test_respuesta_siempre_incorrecta(servicio):
    servicio.respuestas += [mensaje("No puedo")] * 3
    r = servicio.tarea("entrevista")
    assert r.returncode == 1 and "no devolvió un JSON" in r.stdout


@pytest.mark.parametrize(
    ("respuesta", "motivo"),
    [
        ((401, {"error": {"message": f"Clave {CLAVE} incorrecta"}}), "no acepta la clave"),
        ((404, {"error": {"message": "x"}}), "no existen"),
        ((200, {"hola": 1}), "no responde como una API compatible"),
        ((307, "http://127.0.0.1:1/robo"), "error 307"),
    ],
)
def test_errores_del_servicio(servicio, respuesta, motivo):
    servicio.respuestas += [respuesta]
    r = servicio.tarea("entrevista")
    assert r.returncode == 1 and motivo in r.stdout
    assert len(servicio.recibidas) == 1


def test_sin_configurar(servicio):
    (servicio.data / "ia-externa.json").unlink()
    r = servicio.tarea("entrevista")
    assert r.returncode == 1 and "No hay ninguna IA externa configurada" in r.stdout


def test_conexion(servicio):
    servicio.respuestas += [mensaje(llamadas=[("confirmar", {})]), mensaje("Hola"), (400, {"error": "tools"}), mensaje("Hola")]
    assert resultado(servicio.tarea("conexion")) == {"modelo": "casa/m:free", "herramientas": True}
    assert resultado(servicio.tarea("conexion"))["herramientas"] is False
    assert resultado(servicio.tarea("conexion"))["herramientas"] is False


def test_la_busqueda_no_admite_ofertas_inventadas(servicio):
    (servicio.data / "preferences.json").write_text('{"puestos": ["x"]}')
    (servicio.data / "results.json").write_text("[]")
    esquema = json.loads((AGENTE.parent / "results.schema.json").read_text())["properties"]["ofertas"]["items"]
    valores = {"string": "x", "array": [], "integer": 1, "number": 1, "null": None}
    oferta = {}
    for clave, campo in esquema["properties"].items():
        tipo = campo["type"] if isinstance(campo["type"], str) else campo["type"][-1]
        oferta[clave] = campo["enum"][0] if "enum" in campo else valores[tipo]
    oferta["url"] = "https://www.linkedin.com/jobs/view/4500000000"
    servicio.respuestas += [
        mensaje(llamadas=[("abrir_pagina", {"url": "https://127.0.0.1/"}), ("shell", {"orden": "ls"})]),
        mensaje("FASE: FILTRANDO"),
        mensaje(json.dumps({"error": None, "resumen": "", "ofertas": [oferta]})),
    ]
    r = servicio("buscar", "api")
    assert r.returncode == 1 and "ninguna oferta con un enlace real" in r.stdout
    assert "FASE: FILTRANDO" in r.stdout
    assert (servicio.data / "results.json").read_text() == "[]"
    herramientas = [m["content"] for m in servicio.recibidas[1][2]["messages"] if m["role"] == "tool"]
    assert "https públicas" in herramientas[0] and "no existe" in herramientas[1]


# --- Lectura de páginas ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("url", "dominios"),
    [
        ("http://linkedin.com/", None),
        ("https://localhost/", None),
        ("https://10.0.0.1/", None),
        ("https://linkedin.com:8443/", None),
        ("https://a@linkedin.com/", None),
        ("file:///etc/passwd", None),
        ("https://otra.com/", ["linkedin.com"]),
        ("https://falsolinkedin.com/", ["linkedin.com"]),
        ("https://interna.com/", None),
    ],
)
def test_direcciones_no_permitidas(monkeypatch, url, dominios):
    monkeypatch.setattr(web.socket, "getaddrinfo", lambda *_, **__: [(2, 1, 6, "", ("192.168.1.1", 443))])
    with pytest.raises(web.NoDisponible):
        web.Web(dominios).abrir(url)


PAGINA = """<html><head><title>Ofertas</title><script>malo()</script>
<script type="application/ld+json">{"@type":"JobPosting","title":"Analista"}</script></head><body>
<p>Hola <b>mundo</b></p><a href="/jobs/view/analista-en-x-4500000001?trk=a&position=3">Analista</a>
<style>p{}</style></body></html>"""


def test_texto_y_enlaces(monkeypatch):
    class Respuesta:
        headers = type("H", (), {"get_content_type": lambda _: "text/html", "get_content_charset": lambda _: None})()

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def geturl(self):
            return "https://es.linkedin.com/jobs"

        def read(self, _):
            return PAGINA.encode()

    navegador = web.Web(["linkedin.com"])
    monkeypatch.setattr(web.socket, "getaddrinfo", lambda *_, **__: [(2, 1, 6, "", ("8.8.8.8", 443))])
    monkeypatch.setattr(navegador._abridor, "open", lambda *_, **__: Respuesta())
    texto = navegador.abrir("https://www.linkedin.com/jobs")
    assert "Hola mundo" in texto and "Ofertas" in texto and '"JobPosting"' in texto and "malo" not in texto
    assert "[Analista](https://es.linkedin.com/jobs/view/analista-en-x-4500000001)" in texto
    assert navegador.ha_visto("https://www.linkedin.com/jobs/view/4500000001/")
    assert not navegador.ha_visto("https://www.linkedin.com/jobs/view/4500000002")


def test_errores_del_esquema():
    esquema = {
        "type": "object",
        "required": ["a", "b"],
        "properties": {"a": {"type": ["string", "null"]}, "b": {"type": "array", "items": {"type": "integer"}}},
    }
    datos = {"b": [1, True], "c": 1}
    assert list(api.errores(datos, esquema)) == ["respuesta.b[1] debe ser integer"]
    assert datos == {"a": None, "b": [1, True]}
