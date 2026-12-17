"""Comprueba `agente.py` con CLI falsas. No usa la red ni cuentas reales."""

import base64
import json
import os
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
AGENTE = ROOT / "runner" / "agente.py"
CV_ID, TAREA_ID = "a" * 32, "b" * 32
PREVIO = '["resultado anterior"]'


def pdf(texto: str = "") -> bytes:
    """PDF de una página con ese texto, o vacía, como la de un documento escaneado."""
    dibujo = f"BT /F1 12 Tf 20 100 Td ({texto}) Tj ET".encode()
    objetos = [
        b"<</Type/Catalog/Pages 2 0 R>>",
        b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
        b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 300 200]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
        b"<</Length %d>>stream\n%s\nendstream" % (len(dibujo), dibujo),
        b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>",
    ]
    salida, posiciones = b"%PDF-1.7\n", []
    for n, objeto in enumerate(objetos, 1):
        posiciones.append(len(salida))
        salida += b"%d 0 obj%s\nendobj\n" % (n, objeto)
    tabla = b"".join(b"%010d 00000 n \n" % x for x in posiciones)
    final = b"trailer<</Size 6/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % len(salida)
    return salida + b"xref\n0 6\n0000000000 65535 f \n" + tabla + final


def evento_final(provider: str, salida: dict) -> dict:
    """Lo que hace la CLI falsa para devolver la respuesta final como cada una de las reales."""
    if provider == "claude":
        return {"eventos": [{"type": "result", "subtype": "success", "is_error": False, "structured_output": salida}]}
    return {"ultimo_mensaje": salida}


CLI_FALSA = """
import json, sys
sesion, args, stdin, plan = {datos!r}
if sys.argv[1] == "--version":
    print("prueba")
elif sys.argv[1] in ("auth", "login"):
    sys.exit(sesion)
else:
    open(args, "w", encoding="utf-8").write("\\n".join(sys.argv[1:]) + "\\n")
    open(stdin, "wb").write(sys.stdin.buffer.read())
    for evento in plan.get("eventos", []):
        print(json.dumps(evento))
    if "ultimo_mensaje" in plan:
        destino = sys.argv[sys.argv.index("--output-last-message") + 1]
        json.dump(plan["ultimo_mensaje"], open(destino, "w", encoding="utf-8"))
    print(plan.get("stderr", ""), file=sys.stderr)
    sys.exit(plan.get("codigo", 0))
"""


def instalar(bin_dir: Path, nombre: str, codigo: str) -> None:
    """Programa ejecutable, como las CLI reales. En Windows, con el lanzador .exe que usa pip."""
    if os.name == "nt":
        from pip._vendor.distlib.scripts import ScriptMaker

        (bin_dir / f"{nombre}_falsa.py").write_text(f"def main():\n{textwrap.indent(codigo, '    ')}")
        autor = ScriptMaker(None, str(bin_dir))
        autor.executable, autor.variants, autor.clobber = sys.executable, {""}, True
        autor.make(f"{nombre} = {nombre}_falsa:main")
        return
    (bin_dir / nombre).write_text(f"#!{sys.executable}\n{codigo}")
    (bin_dir / nombre).chmod(0o755)


@pytest.fixture
def ejecutar(tmp_path: Path):
    data, bin_dir = tmp_path / "data", tmp_path / "bin"
    data.mkdir()
    bin_dir.mkdir()
    (data / "preferences.json").write_text('{"puestos": ["PUESTO-DE-PRUEBA"]}')
    (data / "results.json").write_text(PREVIO)

    def _ejecutar(provider: str, plan: dict | None = None, sesion: int = 0, orden=None):
        if plan is not None:
            datos = (sesion, str(tmp_path / "args"), str(tmp_path / "stdin"), plan)
            instalar(bin_dir, provider, CLI_FALSA.format(datos=datos))
        r = subprocess.run(
            [sys.executable, AGENTE, *(orden or ["buscar", provider])],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
            env={  # sin jq, pdftotext ni ninguna otra herramienta del sistema
                "PATH": str(bin_dir),
                **{k: os.environ[k] for k in ("HOME", "USERPROFILE", "SYSTEMROOT") if k in os.environ},
                "PYTHONPATH": str(bin_dir),  # donde está la CLI falsa en Windows
                "JOB_HUNTER_DATA_DIR": str(data),
                "JOB_HUNTER_RUN_DIR": str(tmp_path / "run"),
            },
        )
        return r, (data / "results.json").read_text()

    return _ejecutar


@pytest.mark.parametrize("provider", ["claude", "codex"])
def test_genera_results(ejecutar, tmp_path, provider):
    salida = {"error": None, "resumen": "Una revisada", "ofertas": [{"id": "x"}]}
    r, resultados = ejecutar(provider, evento_final(provider, salida))
    assert r.returncode == 0, r.stdout + r.stderr
    assert json.loads(resultados) == [{"id": "x"}]
    assert "[resumen] Una revisada" in r.stdout
    prompt = (tmp_path / "stdin").read_text()
    assert "agente especializado" in prompt and "PUESTO-DE-PRUEBA" in prompt


@pytest.mark.parametrize("provider", ["claude", "codex"])
@pytest.mark.parametrize(
    ("salida", "mensaje"),
    [
        ({"error": "LinkedIn bloqueado", "resumen": "", "ofertas": []}, "LinkedIn bloqueado"),
        ({"otra": "cosa"}, "formato esperado"),
    ],
)
def test_respuesta_con_error(ejecutar, provider, salida, mensaje):
    r, resultados = ejecutar(provider, evento_final(provider, salida))
    assert r.returncode != 0
    assert r.stdout.splitlines()[-1].startswith("ERROR: ") and mensaje in r.stdout
    assert resultados == PREVIO


@pytest.mark.parametrize("provider", ["claude", "codex"])
def test_fallo_de_la_cli(ejecutar, provider):
    r, resultados = ejecutar(provider, {"stderr": "cuota agotada", "codigo": 7})
    assert r.returncode != 0
    assert "código 7: cuota agotada" in r.stdout.splitlines()[-1]
    assert resultados == PREVIO


def test_cli_ausente_sin_sesion_o_no_admitida(ejecutar):
    r, _ = ejecutar("codex")
    assert r.returncode != 0 and "no está instalada" in r.stdout
    r, _ = ejecutar("codex", {}, sesion=1)
    assert r.returncode != 0 and "codex login" in r.stdout
    r, _ = ejecutar("bash")
    assert r.returncode != 0 and "no admitido" in r.stdout


# --- Candidaturas ------------------------------------------------------------


@pytest.fixture
def con_documentos(tmp_path) -> Path:
    data = tmp_path / "data"
    (data / "cvs").mkdir()
    (data / "cvs" / f"{CV_ID}.pdf").write_bytes(pdf("TEXTO-DEL-CV"))
    cv = {"id": CV_ID, "archivo": "CV Íñigo / Peña.pdf", "principal": True, "generado": False, "oferta": None}
    (data / "cvs.json").write_text(json.dumps([cv]))
    (data / "profile.md").write_text("# TEXTO-DEL-PERFIL")
    return data


def test_la_busqueda_incluye_cv_y_perfil(ejecutar, con_documentos, tmp_path):
    salida = {"error": None, "resumen": "", "ofertas": []}
    assert ejecutar("claude", evento_final("claude", salida))[0].returncode == 0
    prompt = (tmp_path / "stdin").read_text()
    assert "TEXTO-DEL-CV" in prompt and "TEXTO-DEL-PERFIL" in prompt


@pytest.fixture
def aplicar(ejecutar, con_documentos, tmp_path):
    data = con_documentos
    datos = {"puesto": "PUESTO-X", "empresa": "EMPRESA-X", "ubicacion": "Madrid", "url": "https://www.linkedin.com/jobs/view/1234567"}
    (data / "applications.json").write_text(json.dumps([{"id": "1234567", "oferta": datos, "cv": {"id": CV_ID}}]))

    def _aplicar(salida: dict, numero: str = "1234567", eventos: list[dict] | None = None):
        plan = evento_final("claude", salida)
        plan["eventos"] = [*(eventos or []), *plan["eventos"]]
        return ejecutar("claude", plan, orden=["candidatura", numero])[0]

    return _aplicar


def test_prepara_candidatura(aplicar, tmp_path):
    r = aplicar({"error": None, "estado": "lista", "resumen": "Hecho", "pendientes": ["Salario"]})
    assert r.returncode == 0, r.stdout + r.stderr
    marca, _, resultado = r.stdout.splitlines()[-1].partition(" ")
    assert marca == "RESULTADO:"
    assert json.loads(resultado) == {"estado": "lista", "resumen": "Hecho", "pendientes": ["Salario"]}
    prompt = (tmp_path / "stdin").read_text()
    for texto in ("Nunca envíes", "jobs/view/1234567\n", "EMPRESA-X", "TEXTO-DEL-CV", str(Path("run/cv/CV-Íñigo-Peña.pdf"))):
        assert texto in prompt
    argumentos = (tmp_path / "args").read_text()
    assert (tmp_path / "run/cv/CV-Íñigo-Peña.pdf").exists()
    assert "file_upload" in argumentos and "javascript_tool" not in argumentos


def test_candidatura_con_error(aplicar):
    salida = {"error": "Chrome no conectado", "estado": "requiere_accion", "resumen": "", "pendientes": []}
    r = aplicar(salida)
    assert r.returncode != 0 and r.stdout.splitlines()[-1] == "ERROR: Chrome no conectado"
    for numero in ("7654321", "1; ls"):
        assert aplicar(salida, numero).returncode != 0


# --- Tareas ---------------------------------------------------------------


@pytest.mark.parametrize("provider", ["claude", "codex"])
@pytest.mark.parametrize(("tipo", "web"), [("analisis", True), ("revision", False), ("cv", False)])
def test_tareas(ejecutar, con_documentos, tmp_path, provider, tipo, web):
    tarea = {
        "id": TAREA_ID,
        "tipo": tipo,
        "oferta_id": None if tipo == "revision" else "1234567",
        "cv_id": CV_ID if tipo == "revision" else None,
        "oferta": None if tipo == "revision" else {"puesto": "PUESTO-X", "url": "https://cl.linkedin.com/jobs/view/1"},
    }
    analisis = {
        "id": "c" * 32, "tipo": "analisis", "oferta_id": "1234567",
        "resultado": {"requisitos": [{"requisito": "REQUISITO-X", "obligatorio": True, "estado": "falta"}]},
    }
    (con_documentos / "tasks.json").write_text(json.dumps([analisis, tarea]))
    largo = {"texto": "x" * 10_000}
    orden = ["tarea", provider, TAREA_ID]
    r, _ = ejecutar(provider, evento_final(provider, largo), orden=orden)
    assert r.returncode == 0, r.stdout + r.stderr
    assert json.loads(r.stdout.splitlines()[-1].removeprefix("RESULTADO: ")) == largo
    prompt = (tmp_path / "stdin").read_text()
    assert "TEXTO-DEL-PERFIL" in prompt and f'<cv id="{CV_ID}">\nTEXTO-DEL-CV' in prompt
    assert ("PUESTO-X" in prompt) == (tipo != "revision")
    assert ("REQUISITO-X" in prompt) == (tipo == "cv")
    argumentos = (tmp_path / "args").read_text()
    assert ("WebFetch" in argumentos or "web_search=live" in argumentos) == web


@pytest.mark.parametrize("borrador", [None, {"perfil": "BORRADOR-X", "preguntas": []}])
def test_entrevista(ejecutar, con_documentos, tmp_path, borrador):
    tarea = {
        "id": TAREA_ID, "tipo": "entrevista", "oferta_id": None, "cv_id": None, "oferta": None, "resultado": borrador,
        "respuestas": [{"pregunta": "P1", "respuesta": "R-UNO"}, {"pregunta": "P2", "respuesta": ""}],
    }
    (con_documentos / "tasks.json").write_text(json.dumps([tarea]))
    salida = {"perfil": "# X", "preguntas": []}
    r, _ = ejecutar("claude", evento_final("claude", salida), orden=["tarea", "claude", TAREA_ID])
    assert r.returncode == 0, r.stdout + r.stderr
    prompt = (tmp_path / "stdin").read_text()
    for texto in ("TEXTO-DEL-PERFIL", "TEXTO-DEL-CV", "PUESTO-DE-PRUEBA", "R-UNO", "(sin responder)"):
        assert texto in prompt
    assert ("BORRADOR-X" in prompt) == (borrador is not None)


def test_tarea_no_admitida(ejecutar, con_documentos):
    (con_documentos / "tasks.json").write_text("[]")
    for id_ in (TAREA_ID, "../x", ""):
        orden = ["tarea", "claude", id_]
        r, _ = ejecutar("claude", {}, orden=orden)
        assert r.returncode != 0 and r.stdout.splitlines()[-1].startswith("ERROR: ")


# --- Modelo ----------------------------------------------------------------------


@pytest.mark.parametrize("provider", ["claude", "codex"])
@pytest.mark.parametrize("modelo", ["modelo-1.5[1m]", ""])
def test_modelo(ejecutar, tmp_path, provider, modelo):
    (tmp_path / "data/preferences.json").write_text('{"puestos": [], "modelos": {"claude": {}}}')
    cuerpo = evento_final(provider, {"error": None, "resumen": "", "ofertas": []})
    r, _ = ejecutar(provider, cuerpo, orden=["buscar", provider, modelo])
    assert r.returncode == 0, r.stdout + r.stderr
    argumentos = (tmp_path / "args").read_text().splitlines()
    if modelo:
        assert argumentos[argumentos.index("--model") + 1] == modelo
    else:
        assert "--model" not in argumentos
    assert '"modelos"' not in (tmp_path / "stdin").read_text()


@pytest.mark.parametrize("modelo", ["--add-dir=/", "a b", "x;ls"])
def test_modelo_no_valido(ejecutar, modelo):
    r, resultados = ejecutar("claude", {}, orden=["buscar", "claude", modelo])
    assert r.returncode != 0 and "modelo no válido" in r.stdout
    assert resultados == PREVIO


@pytest.mark.parametrize("provider", ["claude", "codex"])
def test_la_busqueda_puede_esperar(ejecutar, tmp_path, provider):
    uso = (
        {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "mcp__espera__esperar", "input": {}}]}}
        if provider == "claude"
        else {"type": "item.started", "item": {"type": "mcp_tool_call", "tool": "esperar"}}
    )
    salida = {"error": None, "resumen": "", "ofertas": []}
    r, _ = ejecutar(provider, (plan := evento_final(provider, salida)) | {"eventos": [uso, *plan.get("eventos", [])]})
    assert r.returncode == 0, r.stdout + r.stderr
    assert "[espera]" in r.stdout
    args = (tmp_path / "args").read_text()
    assert json.dumps(str(ROOT / "runner/espera_mcp.py")) in args
    assert "--safe-mode" not in args  # desactivaría la herramienta


def test_servidor_de_espera():
    peticiones = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "esperar", "arguments": {}}},
        {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "otra"}},
    ]
    inicio = time.monotonic()
    r = subprocess.run(
        [sys.executable, ROOT / "runner/espera_mcp.py"],
        input="\n".join(map(json.dumps, peticiones)), capture_output=True, text=True, timeout=30,
    )
    assert time.monotonic() - inicio >= 10
    respuestas = [json.loads(linea) for linea in r.stdout.splitlines()]
    assert [x["id"] for x in respuestas] == [1, 2, 3, 4]
    assert [t["name"] for t in respuestas[1]["result"]["tools"]] == ["esperar"]
    assert "result" in respuestas[2] and "error" in respuestas[3]


@pytest.mark.parametrize("provider", ["claude", "codex"])
def test_la_plantilla_se_envia_como_texto_e_imagen(ejecutar, con_documentos, tmp_path, provider):
    (con_documentos / "plantilla.pdf").write_bytes(pdf("TEXTO-PLANTILLA"))
    tarea = {"id": TAREA_ID, "tipo": "cv", "oferta_id": None, "cv_id": None, "oferta": None}
    (con_documentos / "tasks.json").write_text(json.dumps([tarea]))
    orden = ["tarea", provider, TAREA_ID]
    r, _ = ejecutar(provider, evento_final(provider, {"a": 1}), orden=orden)
    assert r.returncode == 0, r.stdout + r.stderr
    entrada, args = (tmp_path / "stdin").read_text(), (tmp_path / "args").read_text()
    if provider == "claude":
        texto, imagen = json.loads(entrada)["message"]["content"]
        assert imagen["source"]["media_type"] == "image/png"
        assert base64.b64decode(imagen["source"]["data"]).startswith(b"\x89PNG")
        entrada = texto["text"]
    else:
        assert f"--image={tmp_path / 'run' / 'plantilla-1.png'}" in args
    assert '<plantilla paginas_en_imagen="1">\nTEXTO-PLANTILLA' in entrada


def test_la_busqueda_solo_abre_los_portales_elegidos(ejecutar, tmp_path):
    prefs = tmp_path / "data" / "preferences.json"
    salida = evento_final("claude", {"error": None, "resumen": "", "ofertas": []})

    def permisos(*dominios):
        prefs.write_text(json.dumps({"portales": [{"nombre": "X", "dominio": d} for d in dominios]}))
        r, _ = ejecutar("claude", salida)
        return r, (tmp_path / "args").read_text()

    assert "WebFetch(domain:linkedin.com)" in (ejecutar("claude", salida), (tmp_path / "args").read_text())[1]
    r, args = permisos("infojobs.net")
    assert r.returncode == 0, r.stdout
    assert "WebFetch(domain:infojobs.net),WebFetch(domain:*.infojobs.net)" in args and "linkedin" not in args
    r, _ = permisos("a.com),Bash(*")
    assert r.returncode != 0 and "Dominio no válido" in r.stdout


@pytest.mark.parametrize("tipo", ["portales", "empresas"])
@pytest.mark.parametrize("provider", ["claude", "codex"])
def test_recomendar_no_recibe_datos_personales(ejecutar, con_documentos, tmp_path, provider, tipo):
    tarea = {"id": TAREA_ID, "tipo": tipo, "oferta_id": None, "cv_id": None, "oferta": None}
    (con_documentos / "tasks.json").write_text(json.dumps([tarea]))
    orden = ["tarea", provider, TAREA_ID]
    r, _ = ejecutar(provider, evento_final(provider, {"a": 1}), orden=orden)
    assert r.returncode == 0, r.stdout + r.stderr
    prompt = (tmp_path / "stdin").read_text()
    assert "PUESTO-DE-PRUEBA" in prompt
    assert "TEXTO-DEL-PERFIL" not in prompt and "TEXTO-DEL-CV" not in prompt


@pytest.mark.parametrize(
    ("tipos", "linkedin", "infojobs"),
    [(["ofertas"], False, True), (["publicaciones"], True, False), (["ofertas", "publicaciones"], True, True)],
)
def test_tipos_de_busqueda(ejecutar, tmp_path, tipos, linkedin, infojobs):
    prefs = {"tipos_busqueda": tipos, "portales": [{"nombre": "X", "dominio": "infojobs.net"}]}
    (tmp_path / "data" / "preferences.json").write_text(json.dumps(prefs))
    r, _ = ejecutar("claude", evento_final("claude", {"error": None, "resumen": "", "ofertas": []}))
    assert r.returncode == 0, r.stdout
    args, entrada = (tmp_path / "args").read_text(), (tmp_path / "stdin").read_text()
    assert ("domain:linkedin.com" in args) == linkedin == ("## Publicaciones de LinkedIn" in entrada)
    assert ("domain:infojobs.net" in args) == infojobs


@pytest.mark.parametrize("provider", ["claude", "codex"])
@pytest.mark.parametrize("texto", ["", "TEXTO-PEGADO"])
def test_evaluar_oferta(ejecutar, con_documentos, tmp_path, provider, texto):
    tarea = {"id": TAREA_ID, "tipo": "evaluacion", "oferta_id": "1", "oferta": {"url": "https://www.x.cl/7"}, "texto": texto}
    (con_documentos / "tasks.json").write_text(json.dumps([tarea]))
    orden = ["tarea", provider, TAREA_ID]
    r, _ = ejecutar(provider, evento_final(provider, {"error": None}), orden=orden)
    assert r.returncode == 0, r.stdout + r.stderr
    prompt, args = (tmp_path / "stdin").read_text(), (tmp_path / "args").read_text()
    assert "https://www.x.cl/7" in prompt and "TEXTO-DEL-PERFIL" in prompt
    assert ("<texto_de_la_oferta>\nTEXTO-PEGADO" in prompt) == bool(texto)
    assert ("domain:x.cl" in args or "web_search=live" in args) == (not texto)
    esquema = json.loads((tmp_path / "run/esquema.json").read_text())
    assert "requisitos" in esquema["properties"]["analisis"]["properties"] and "analisis" in esquema["required"]

    r, _ = ejecutar(provider, evento_final(provider, {"error": "El portal pide\niniciar sesión."}), orden=orden)
    assert r.returncode != 0 and r.stdout.splitlines()[-1] == "ERROR: El portal pide iniciar sesión."


def test_la_busqueda_conoce_las_empresas_y_lo_ya_aplicado(ejecutar, tmp_path):
    empresas = [{"nombre": "CCU", "web": "ccu.cl"}, {"nombre": "Rappi", "web": None}, "Antigua"]
    data = tmp_path / "data"
    (data / "preferences.json").write_text(json.dumps({"empresas": empresas}))
    (data / "applications.json").write_text(json.dumps([{"oferta": {"puesto": "YA-APLICADO", "empresa": "X", "url": "u"}}]))
    r, _ = ejecutar("claude", evento_final("claude", {"error": None, "resumen": "", "ofertas": []}))
    assert r.returncode == 0, r.stdout
    assert "domain:ccu.cl" in (tmp_path / "args").read_text() and "domain:linkedin.com" in (tmp_path / "args").read_text()
    entrada = (tmp_path / "stdin").read_text()
    assert '<ya_aplicadas>\n[{"puesto":"YA-APLICADO"' in entrada


@pytest.mark.parametrize("nulo", ["{{null}}", "${null}", "", " null ", None])
def test_un_nulo_escrito_como_texto_no_es_un_error(ejecutar, nulo):
    r, resultados = ejecutar("claude", evento_final("claude", {"error": nulo, "resumen": "", "ofertas": []}))
    assert r.returncode == 0 and json.loads(resultados) == [] and "[aviso]" not in r.stdout


@pytest.mark.parametrize("provider", ["claude", "codex"])
def test_perfil_desde_un_cv(ejecutar, con_documentos, tmp_path, provider):
    tarea = {"id": TAREA_ID, "tipo": "perfil", "oferta_id": None, "cv_id": CV_ID, "oferta": None}
    (con_documentos / "tasks.json").write_text(json.dumps([tarea]))
    orden = ["tarea", provider, TAREA_ID]
    r, _ = ejecutar(provider, evento_final(provider, {"perfil": "# A", "avisos": []}), orden=orden)
    assert r.returncode == 0, r.stdout + r.stderr
    prompt, args = (tmp_path / "stdin").read_text(), (tmp_path / "args").read_text()
    assert "TEXTO-DEL-CV" in prompt and "TEXTO-DEL-PERFIL" in prompt
    assert "WebFetch" not in args and "web_search=live" not in args

    (con_documentos / "cvs" / f"{CV_ID}.pdf").write_bytes(pdf())  # escaneado
    r, _ = ejecutar(provider, None, orden=orden)
    assert r.returncode != 0 and "escaneado" in r.stdout.splitlines()[-1]
    (con_documentos / "cvs" / f"{CV_ID}.pdf").write_bytes(b"%PDF-1.7")  # dañado
    r, _ = ejecutar(provider, None, orden=orden)
    assert r.stdout.splitlines()[-1] == "ERROR: No se pudo leer el CV."


@pytest.mark.parametrize("provider", ["claude", "codex"])
def test_mejorar_la_compatibilidad(ejecutar, con_documentos, tmp_path, provider):
    oferta = {"puesto": "PUESTO-X", "empresa": "E", "compatibilidad": 44, "requisitos_faltantes": ["FALTA-B"]}
    analisis = {
        "id": "c" * 32, "tipo": "analisis", "oferta_id": "1",
        "resultado": {"compatibilidad_perfil": 62, "requisitos": [{"requisito": "REQUISITO-A", "estado": "falta"}]},
    }
    mejora = {
        "id": TAREA_ID, "tipo": "mejora", "oferta_id": None, "cv_id": None, "oferta": None, "resultado": {"perfil": "BORRADOR-X"},
        "ofertas": [{"oferta_id": "1", "oferta": oferta}, {"oferta_id": "2", "oferta": oferta}],
        "respuestas": [{"pregunta": "P", "respuesta": "R-UNO"}],
    }
    (con_documentos / "tasks.json").write_text(json.dumps([analisis, mejora]))
    r, _ = ejecutar(provider, evento_final(provider, {"perfil": "# A"}), orden=["tarea", provider, TAREA_ID])
    assert r.returncode == 0, r.stdout + r.stderr
    prompt, args = (tmp_path / "stdin").read_text(), (tmp_path / "args").read_text()
    primera, segunda = prompt.split("<ofertas>\n")[1].split("\n</ofertas>")[0].splitlines()
    assert "REQUISITO-A" in primera and '"compatibilidad_previa":62' in primera
    assert "FALTA-B" in segunda and '"compatibilidad_previa":44' in segunda  # su análisis falló
    for texto in ("TEXTO-DEL-PERFIL", "TEXTO-DEL-CV", "BORRADOR-X", "R-UNO"):
        assert texto in prompt
    assert "No hay oferta concreta" not in prompt
    assert "WebFetch" not in args and "web_search=live" not in args


def test_codex_instalado_con_npm_en_windows(tmp_path, monkeypatch):
    sys.path.insert(0, str(ROOT / "runner"))
    import cli

    monkeypatch.setattr(cli.shutil, "which", lambda _: str(tmp_path / "codex.CMD"))
    with pytest.raises(cli.Fallo, match="No se encuentra el ejecutable"):
        cli.localizar("codex")
    ejecutable = tmp_path / "node_modules/@openai/codex-win32-x64/vendor/x/codex/codex.exe"
    ejecutable.parent.mkdir(parents=True)
    ejecutable.touch()
    assert cli.localizar("codex") == str(ejecutable)


def test_el_registro_admite_texto_suelto_en_los_eventos():
    sys.path.insert(0, str(ROOT / "runner"))
    import cli

    contenido = ["texto", {"type": "tool_result", "content": ["Error: sin conexión", {"type": "image"}]}]
    evento = {"type": "user", "message": {"content": contenido}}
    assert list(cli._registro_claude(evento)) == ["[aviso] Error: sin conexión "]


def test_recuerda_el_chrome_que_elige_la_persona(aplicar, tmp_path):
    chrome = {"id": "2bd3e71e-840a-44f5-9c0f-3704115e0ab5", "nombre": "Portátil"}
    salida = {"error": None, "estado": "lista", "resumen": "", "pendientes": [], "navegador": chrome}
    uso = {"type": "tool_use", "id": "t1", "name": "mcp__claude-in-chrome__switch_browser", "input": {}}
    pregunta = {"type": "assistant", "message": {"content": [uso]}}
    fallo = {"type": "tool_result", "tool_use_id": "t1", "is_error": True, "content": "nadie respondió"}
    guardado = tmp_path / "data/navegador.json"

    # La IA no puede elegirlo por su cuenta: solo vale si se ha preguntado y alguien ha respondido.
    assert aplicar(salida).returncode == 0 and not guardado.exists()
    aplicar(salida, eventos=[pregunta, {"type": "user", "message": {"content": [fallo]}}])
    assert not guardado.exists()
    assert chrome["id"] not in (tmp_path / "stdin").read_text("utf-8")

    r = aplicar(salida, eventos=[pregunta])
    assert "[elegir] Hay varios Chrome" in r.stdout
    assert json.loads(guardado.read_text("utf-8")) == chrome
    aplicar(salida | {"navegador": None})
    assert chrome["id"] in (tmp_path / "stdin").read_text("utf-8")  # la siguiente oferta ya lo conoce


@pytest.mark.parametrize("provider", ["claude", "codex"])
def test_un_evento_inesperado_no_detiene_el_trabajo(ejecutar, provider):
    denegada = {
        "type": "system", "subtype": "permission_denied", "tool_name": "mcp__claude-in-chrome__browser_batch",
        "message": "Permission to use mcp__claude-in-chrome__browser_batch has been denied",
    }  # fmt: skip
    plan = evento_final(provider, {"error": None, "resumen": "", "ofertas": []})
    raros = [denegada, {"type": "user", "message": "texto"}, {"type": "assistant", "message": {"content": [{"type": "text"}]}}]
    raros += [{"type": "item.completed", "item": "texto"}, {"type": "item.completed", "item": {"type": "agent_message"}}]
    plan["eventos"] = [*raros, *plan.get("eventos", [])]
    r, _ = ejecutar(provider, plan)
    assert r.returncode == 0, r.stdout + r.stderr
    if provider == "claude":
        assert "[aviso] Herramienta no permitida: browser_batch" in r.stdout


def tarea_de(tipo: str, tmp_path: Path) -> list[str]:
    datos = {"id": "c" * 32, "tipo": tipo, "oferta_id": None, "cv_id": None, "oferta": None}
    (tmp_path / "data/tasks.json").write_text(json.dumps([datos]))
    return ["tarea", "claude", "c" * 32]


def resultado_de(r) -> dict:
    return json.loads(r.stdout.splitlines()[-1].removeprefix("RESULTADO: "))


def test_diagnostico(ejecutar, tmp_path):
    orden = tarea_de("diagnostico", tmp_path)
    r, _ = ejecutar("claude", orden=orden)  # sin ningún agente también responde
    assert r.returncode == 0, r.stdout + r.stderr
    ninguno = {"version": None, "sesion": False, "problema": None}
    assert resultado_de(r)["agentes"] == {"claude": ninguno, "codex": ninguno}
    ejecutar("codex", {}, sesion=1, orden=orden)
    r, _ = ejecutar("claude", {}, orden=orden)
    assert resultado_de(r)["agentes"] == {
        "claude": {"version": "prueba", "sesion": True, "problema": None},
        "codex": {"version": "prueba", "sesion": False, "problema": None},
    }
    assert not (tmp_path / "args").exists()  # no se ha usado la IA


def test_comprobar_chrome(ejecutar, tmp_path):
    orden = tarea_de("chrome", tmp_path)
    salida = {"error": None, "nombre": "Portátil", "navegador": None}
    r, _ = ejecutar("claude", evento_final("claude", salida), orden=orden)
    assert r.returncode == 0 and resultado_de(r) == {"nombre": "Portátil"}
    argumentos = (tmp_path / "args").read_text("utf-8")
    assert "switch_browser" in argumentos and "navigate" not in argumentos and "computer" not in argumentos
    r, _ = ejecutar("claude", evento_final("claude", salida | {"nombre": ""}), orden=orden)
    assert r.returncode == 1 and "No hay ningún Chrome conectado" in r.stdout
