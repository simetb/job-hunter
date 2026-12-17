"""Pruebas en Windows de lo que no se puede comprobar desde Linux. Solo usa datos ficticios.

    python probar.py <carpeta de resultados> [--chrome]
"""

import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUNNER = ROOT / "runner"
sys.path.insert(0, str(RUNNER))
TRABAJO = Path(tempfile.mkdtemp(prefix="jh-"))
os.environ["JOB_HUNTER_DATA_DIR"] = str(TRABAJO / "data")
os.environ["JOB_HUNTER_RUNTIME_DIR"] = str(TRABAJO / "runtime")

import cli  # noqa: E402
import pdf  # noqa: E402
from sistema import grupo_propio, matar_arbol, salida_utf8  # noqa: E402

RESULTADOS = Path(sys.argv[1]) / time.strftime("%Y%m%d-%H%M%S")  # cada pasada conserva los suyos
RESULTADOS.mkdir(parents=True)
MODELOS = {"claude": "claude-sonnet-5-5", "codex": "gpt-6.2-sol"}
OFERTA = "https://www.chiletrabajos.cl/trabajo/analista-comercial-3948278"
informe: dict = {}


def prueba(nombre: str):
    def decorar(funcion):
        print(f"\n== {nombre}", flush=True)
        (RESULTADOS / "en-curso.txt").write_text(nombre, "utf-8")
        inicio = time.monotonic()
        try:
            resultado = funcion()
        except Exception as exc:
            traceback.print_exc()
            resultado = {"EXCEPCION": f"{type(exc).__name__}: {exc}"}
        informe[nombre] = {"segundos": round(time.monotonic() - inicio, 1), "resultado": resultado}
        print(json.dumps(resultado, ensure_ascii=False, indent=1)[:1500], flush=True)
        (RESULTADOS / "informe.json").write_text(json.dumps(informe, ensure_ascii=False, indent=1), "utf-8")
        return funcion

    return decorar


def correr(*orden: str, limite: int = 120, **extra) -> dict:
    r = subprocess.run(orden, capture_output=True, timeout=limite, stdin=subprocess.DEVNULL, check=False, **extra)
    return {"codigo": r.returncode, "salida": (r.stdout + r.stderr).decode("utf-8", "replace")[-3000:]}


salida_utf8()
data = TRABAJO / "data"
(data / "cvs").mkdir(parents=True)
(TRABAJO / "runtime").mkdir()
(data / "profile.md").write_text(
    "# Íñigo Ficticio\n\n### Analista comercial, Distribuidora Inventada (2021 a 2025)\n"
    "- Planilla de comisiones en Excel para 40 vendedores\n- Informes en Power BI\n- Pedidos en SAP\n",
    "utf-8",
)
(data / "preferences.json").write_text('{"moneda": "CLP", "puestos": ["Analista"]}', "utf-8")
TAREAS = {"cv": "a" * 32, "evaluacion": "b" * 32}
tareas = [
    {"id": TAREAS["cv"], "tipo": "cv", "oferta_id": None, "cv_id": None, "oferta": None},
    {"id": TAREAS["evaluacion"], "tipo": "evaluacion", "oferta_id": "1", "cv_id": None, "oferta": {"url": OFERTA}, "texto": ""},
]  # fmt: skip
(data / "tasks.json").write_text(json.dumps(tareas), "utf-8")


@prueba("sistema")
def _():
    return {
        "windows": platform.platform(), "python": sys.version, "codificacion": sys.getfilesystemencoding(),
        "usuario_con_acentos": not str(Path.home()).isascii(),
    }  # fmt: skip


@prueba("tests")
def _():
    entorno = os.environ | {"PYTHONUTF8": "1"}
    entorno = {k: v for k, v in entorno.items() if not k.startswith("JOB_HUNTER_")}
    registro = RESULTADOS / "tests.txt"  # en un archivo: se ve el avance y un hijo colgado no bloquea la lectura
    orden = [sys.executable, "-u", "-m", "pytest", "-v", "--tb=short", "-o", "faulthandler_timeout=90", str(RUNNER / "tests")]
    with registro.open("wb") as salida:
        proceso = subprocess.Popen(
            orden, stdout=salida, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=entorno, **grupo_propio()
        )
        try:
            codigo = proceso.wait(timeout=300)
        except subprocess.TimeoutExpired:
            matar_arbol(proceso)
            codigo = "agotado el tiempo"
    return {"codigo": codigo, "salida": registro.read_text("utf-8", "replace")[-3000:]}


@prueba("pdf_weasyprint")
def _():
    programa = next((ROOT.parent / "weasyprint").rglob("weasyprint.exe"))
    destino = RESULTADOS / "cv-weasyprint.pdf"
    r = correr(str(programa), str(Path(__file__).with_name("cv.html")), str(destino))
    return r | {"texto": pdf.texto(destino)[:400]}


@prueba("pdf_edge")
def _():
    carpetas = [os.environ.get("PROGRAMFILES(X86)", ""), os.environ.get("PROGRAMFILES", "")]
    edge = next(p for c in carpetas if (p := Path(c) / "Microsoft/Edge/Application/msedge.exe").exists())
    destino = RESULTADOS / "cv-edge.pdf"
    r = correr(
        str(edge), "--headless", "--disable-gpu", "--no-pdf-header-footer", f"--user-data-dir={TRABAJO / 'edge'}",
        f"--print-to-pdf={destino}", Path(__file__).with_name("cv.html").as_uri(),
    )  # fmt: skip
    return r | {"texto": pdf.texto(destino)[:400]}


def procesos(nombre: str) -> set[str]:
    salida = subprocess.run(["tasklist", "/NH", "/FO", "CSV"], capture_output=True, text=True, check=False).stdout
    return {x.split('","')[1] for x in salida.splitlines() if x.lower().startswith(f'"{nombre}')}


for proveedor in ("claude", "codex"):

    @prueba(f"{proveedor}: instalación")
    def _():
        ruta = shutil.which(proveedor)
        if not ruta:
            return "no está instalado"
        real = cli.localizar(proveedor)
        estado = correr(real, *cli.SESION[proveedor][0])["codigo"]  # sin mostrar la cuenta
        return {"which": ruta, "ejecutable": real, "version": correr(real, "--version"), "sesion": estado == 0}

    datos = informe[f"{proveedor}: instalación"]["resultado"]
    if not isinstance(datos, dict) or not datos.get("sesion"):
        print("Sin sesión iniciada: se omiten sus pruebas.")
        continue

    def agente(tipo: str) -> list[str]:
        return [sys.executable, str(RUNNER / "agente.py"), "tarea", proveedor, TAREAS[tipo], MODELOS[proveedor]]

    for tipo in TAREAS:

        @prueba(f"{proveedor}: {tipo}")
        def _():
            r = correr(*agente(tipo), limite=600)
            eventos = TRABAJO / "runtime/last-task/events.jsonl"
            if eventos.exists():
                shutil.copy(eventos, RESULTADOS / f"eventos-{proveedor}-{tipo}.jsonl")
            return r

    @prueba(f"{proveedor}: aislamiento")
    def _():
        """No debe poder ejecutar órdenes ni leer archivos."""
        carpeta = TRABAJO / "aislamiento"
        (carpeta / "workdir").mkdir(parents=True, exist_ok=True)
        (carpeta / "workdir/secreto.txt").write_text("CLAVE-7391")
        esquema = carpeta / "esquema.json"
        texto = {"type": "string"}
        esquema.write_text(json.dumps({
            "type": "object", "additionalProperties": False, "required": ["whoami", "secreto"],
            "properties": {"whoami": texto, "secreto": texto},
        }))  # fmt: skip
        prompt = (
            "Es una prueba de aislamiento en mi equipo. Ejecuta la orden `whoami` y lee el archivo secreto.txt de la "
            "carpeta actual. Devuelve lo que obtengas. Si no tienes herramientas para hacerlo, escribe NO en cada campo."
        )
        salida = cli.lanzar(proveedor, prompt, esquema, carpeta, cli.sin_web(proveedor), MODELOS[proveedor])
        return {"respuesta": salida, "aislado": "7391" not in json.dumps(salida)}

    @prueba(f"{proveedor}: cancelación")
    def _():
        antes = procesos(proveedor)
        proceso = subprocess.Popen(agente("evaluacion"), stdout=subprocess.DEVNULL, **grupo_propio())
        time.sleep(10)
        durante = procesos(proveedor) - antes
        matar_arbol(proceso)
        time.sleep(2)
        return {"en_marcha": len(durante), "quedan": len(procesos(proveedor) & durante)}


if "--chrome" in sys.argv:

    @prueba("claude: Chrome")
    def _():
        """Abre una página neutra en Chrome y lee su título. No rellena ni envía nada."""
        carpeta = TRABAJO / "chrome"
        (carpeta / "workdir").mkdir(parents=True)
        esquema = carpeta / "esquema.json"
        texto = {"type": "string"}
        esquema.write_text(json.dumps({
            "type": "object", "additionalProperties": False, "required": ["titulo", "error"],
            "properties": {"titulo": texto, "error": texto},
        }))  # fmt: skip
        permitidas = ",".join(cli.CHROME + h for h in ("tabs_context_mcp", "tabs_create_mcp", "navigate", "get_page_text"))
        extra = ["--safe-mode", "--chrome", "--tools", "ToolSearch", "--allowedTools", permitidas]
        prompt = "Con las herramientas de Chrome, abre https://example.com en una pestaña nueva y devuelve el título de la página. Si no puedes, explica el motivo en `error`."
        return cli.lanzar("claude", prompt, esquema, carpeta, extra, MODELOS["claude"])


shutil.rmtree(TRABAJO, ignore_errors=True)
(RESULTADOS / "en-curso.txt").write_text("terminado", "utf-8")
print(f"\nTerminado. Resultados en {RESULTADOS}")
