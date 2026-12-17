"""Comprueba los scripts de los agentes con CLI falsas. No usa la red ni cuentas reales."""

import json
import os
import subprocess
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CV_ID, TAREA_ID = "a" * 32, "b" * 32
PREVIO = '["resultado anterior"]'


def evento_final(provider: str, salida: dict) -> str:
    """Código Bash que emite la respuesta final como lo hace cada CLI."""
    if provider == "claude":
        evento = {"type": "result", "subtype": "success", "is_error": False, "structured_output": salida}
        return f"cat <<'X'\n{json.dumps(evento)}\nX"
    # codex: la respuesta va al archivo de --output-last-message
    return (
        'while [[ $1 != --output-last-message ]]; do shift; done\n'
        f"cat >\"$2\" <<'X'\n{json.dumps(salida)}\nX"
    )


@pytest.fixture
def ejecutar(tmp_path: Path):
    data, bin_dir = tmp_path / "data", tmp_path / "bin"
    data.mkdir()
    bin_dir.mkdir()
    (data / "preferences.json").write_text('{"puestos": ["PUESTO-DE-PRUEBA"]}')
    (data / "results.json").write_text(PREVIO)
    for cmd in ("bash", "jq", "cat", "date", "dirname", "head", "tail", "tee", "sed", "rm", "mv", "mkdir", "mktemp", "cp", "base64"):
        (bin_dir / cmd).symlink_to(f"/usr/bin/{cmd}")

    def _ejecutar(provider: str, cuerpo: str | None = None, sesion: int = 0, orden=None):
        if cuerpo is not None:
            cli = bin_dir / provider
            cli.write_text(
                "#!/usr/bin/bash\n"
                'case "$1" in\n'
                "  --version) echo prueba; exit ;;\n"
                f"  auth|login) exit {sesion} ;;\n"
                "esac\n"
                f'printf "%s\\n" "$@" >"{tmp_path}/args"\n'
                f'cat >"{tmp_path}/stdin"\n{cuerpo}\n'
            )
            cli.chmod(0o755)
        r = subprocess.run(
            orden or [ROOT / "runner/run-agent.sh", provider],
            capture_output=True,
            text=True,
            timeout=30,
            env={
                "PATH": str(bin_dir),
                "HOME": os.environ["HOME"],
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
    r, resultados = ejecutar(provider, "echo 'cuota agotada' >&2; exit 7")
    assert r.returncode != 0
    assert "código 7: cuota agotada" in r.stdout.splitlines()[-1]
    assert resultados == PREVIO


def test_cli_ausente_sin_sesion_o_no_admitida(ejecutar):
    r, _ = ejecutar("codex")
    assert r.returncode != 0 and "no está instalada" in r.stdout
    r, _ = ejecutar("codex", "", sesion=1)
    assert r.returncode != 0 and "codex login" in r.stdout
    r, _ = ejecutar("bash")
    assert r.returncode != 0 and "no admitido" in r.stdout


# --- apply-agent.sh ------------------------------------------------------------


@pytest.fixture
def con_documentos(tmp_path) -> Path:
    data = tmp_path / "data"
    (data / "cvs").mkdir()
    (data / "cvs" / f"{CV_ID}.pdf").write_bytes(b"%PDF-1.7")
    cv = {"id": CV_ID, "archivo": "CV Íñigo / Peña.pdf", "principal": True, "generado": False, "oferta": None}
    (data / "cvs.json").write_text(json.dumps([cv]))
    (data / "profile.md").write_text("# TEXTO-DEL-PERFIL")
    pdftotext = tmp_path / "bin" / "pdftotext"
    pdftotext.write_text("#!/usr/bin/bash\necho TEXTO-DEL-CV\n")
    pdftotext.chmod(0o755)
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

    def _aplicar(salida: dict, numero: str = "1234567"):
        orden = [ROOT / "runner/apply-agent.sh", numero]
        return ejecutar("claude", evento_final("claude", salida), orden=orden)[0]

    return _aplicar


def test_prepara_candidatura(aplicar, tmp_path):
    r = aplicar({"error": None, "estado": "lista", "resumen": "Hecho", "pendientes": ["Salario"]})
    assert r.returncode == 0, r.stdout + r.stderr
    marca, _, resultado = r.stdout.splitlines()[-1].partition(" ")
    assert marca == "RESULTADO:"
    assert json.loads(resultado) == {"estado": "lista", "resumen": "Hecho", "pendientes": ["Salario"]}
    prompt = (tmp_path / "stdin").read_text()
    for texto in ("Nunca envíes", "jobs/view/1234567\n", "EMPRESA-X", "TEXTO-DEL-CV", "run/cv/CV-Íñigo-Peña.pdf"):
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


# --- task-agent.sh ---------------------------------------------------------------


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
    orden = [ROOT / "runner/task-agent.sh", provider, TAREA_ID]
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
    r, _ = ejecutar("claude", evento_final("claude", salida), orden=[ROOT / "runner/task-agent.sh", "claude", TAREA_ID])
    assert r.returncode == 0, r.stdout + r.stderr
    prompt = (tmp_path / "stdin").read_text()
    for texto in ("TEXTO-DEL-PERFIL", "TEXTO-DEL-CV", "PUESTO-DE-PRUEBA", "R-UNO", "(sin responder)"):
        assert texto in prompt
    assert ("BORRADOR-X" in prompt) == (borrador is not None)


def test_tarea_no_admitida(ejecutar, con_documentos):
    (con_documentos / "tasks.json").write_text("[]")
    for id_ in (TAREA_ID, "../x", ""):
        orden = [ROOT / "runner/task-agent.sh", "claude", id_]
        r, _ = ejecutar("claude", "", orden=orden)
        assert r.returncode != 0 and r.stdout.splitlines()[-1].startswith("ERROR: ")


# --- Modelo ----------------------------------------------------------------------


@pytest.mark.parametrize("provider", ["claude", "codex"])
@pytest.mark.parametrize("modelo", ["modelo-1.5[1m]", ""])
def test_modelo(ejecutar, tmp_path, provider, modelo):
    (tmp_path / "data/preferences.json").write_text('{"puestos": [], "modelos": {"claude": {}}}')
    cuerpo = evento_final(provider, {"error": None, "resumen": "", "ofertas": []})
    r, _ = ejecutar(provider, cuerpo, orden=[ROOT / "runner/run-agent.sh", provider, modelo])
    assert r.returncode == 0, r.stdout + r.stderr
    argumentos = (tmp_path / "args").read_text().splitlines()
    if modelo:
        assert argumentos[argumentos.index("--model") + 1] == modelo
    else:
        assert "--model" not in argumentos
    assert '"modelos"' not in (tmp_path / "stdin").read_text()


@pytest.mark.parametrize("modelo", ["--add-dir=/", "a b", "x;ls"])
def test_modelo_no_valido(ejecutar, modelo):
    r, resultados = ejecutar("claude", "", orden=[ROOT / "runner/run-agent.sh", "claude", modelo])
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
    r, _ = ejecutar(provider, f"echo '{json.dumps(uso)}'\n{evento_final(provider, salida)}")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "[espera]" in r.stdout
    args = (tmp_path / "args").read_text()
    assert str(ROOT / "runner/espera_mcp.py") in args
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
        ["python3", ROOT / "runner/espera_mcp.py"],
        input="\n".join(map(json.dumps, peticiones)), capture_output=True, text=True, timeout=30,
    )
    assert time.monotonic() - inicio >= 10
    respuestas = [json.loads(linea) for linea in r.stdout.splitlines()]
    assert [x["id"] for x in respuestas] == [1, 2, 3, 4]
    assert [t["name"] for t in respuestas[1]["result"]["tools"]] == ["esperar"]
    assert "result" in respuestas[2] and "error" in respuestas[3]


@pytest.mark.parametrize("provider", ["claude", "codex"])
def test_la_plantilla_se_envia_como_texto_e_imagen(ejecutar, con_documentos, tmp_path, provider):
    (con_documentos / "plantilla.pdf").write_bytes(b"%PDF-1.7")
    pdftoppm = tmp_path / "bin" / "pdftoppm"
    pdftoppm.write_text('#!/usr/bin/bash\necho PNG >"${@: -1}-1.png"\n')
    pdftoppm.chmod(0o755)
    tarea = {"id": TAREA_ID, "tipo": "cv", "oferta_id": None, "cv_id": None, "oferta": None}
    (con_documentos / "tasks.json").write_text(json.dumps([tarea]))
    orden = [ROOT / "runner/task-agent.sh", provider, TAREA_ID]
    r, _ = ejecutar(provider, evento_final(provider, {"a": 1}), orden=orden)
    assert r.returncode == 0, r.stdout + r.stderr
    entrada, args = (tmp_path / "stdin").read_text(), (tmp_path / "args").read_text()
    if provider == "claude":
        texto, imagen = json.loads(entrada)["message"]["content"]
        assert imagen["source"] == {"type": "base64", "media_type": "image/png", "data": "UE5HCg=="}
        entrada = texto["text"]
    else:
        assert f"--image={tmp_path}/run/plantilla-1.png" in args
    assert '<plantilla paginas_en_imagen="1">\nTEXTO-DEL-CV' in entrada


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
    orden = [ROOT / "runner/task-agent.sh", provider, TAREA_ID]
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
    orden = [ROOT / "runner/task-agent.sh", provider, TAREA_ID]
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
    orden = [ROOT / "runner/task-agent.sh", provider, TAREA_ID]
    r, _ = ejecutar(provider, evento_final(provider, {"perfil": "# A", "avisos": []}), orden=orden)
    assert r.returncode == 0, r.stdout + r.stderr
    prompt, args = (tmp_path / "stdin").read_text(), (tmp_path / "args").read_text()
    assert "TEXTO-DEL-CV" in prompt and "TEXTO-DEL-PERFIL" in prompt
    assert "WebFetch" not in args and "web_search=live" not in args

    (tmp_path / "bin" / "pdftotext").write_text("#!/usr/bin/bash\n")  # escaneado
    r, _ = ejecutar(provider, None, orden=orden)
    assert r.returncode != 0 and "escaneado" in r.stdout.splitlines()[-1]
