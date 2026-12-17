#!/usr/bin/env python3
"""Ejecuta un trabajo con la IA indicada: `claude`, `codex` o `api`, la externa. Lo lanza `worker.py`, en un proceso aparte.

    agente.py buscar <ia> [modelo]                     genera data/results.json
    agente.py tarea <ia> <id> [modelo]                 tarea de data/tasks.json
    agente.py candidatura <id de la oferta> [modelo]   propuesta de data/applications.json

Escribe el progreso en stdout. Si falla, la última línea es "ERROR: motivo" y el código de salida es
distinto de 0. Las tareas y candidaturas terminan con "RESULTADO: {json}".
"""

import json
import os
import re
import shutil
import sys
import tempfile
from datetime import date
from pathlib import Path
from typing import Any

import api
import cli
import pdf
from cli import Fallo
from sistema import DATA, ROOT, RUNTIME, salida_utf8
from web import Web

PROMPTS = ROOT / "prompts"
ESQUEMAS = ROOT / "runner"
LINKEDIN = "linkedin.com"
SIN_FORMATO = "{} no devolvió un JSON con el formato esperado."


# --- Datos y bloques del prompt ----------------------------------------------------


def leer(nombre: str, defecto: Any) -> Any:
    """Contenido de un JSON de data/, o `defecto` si no existe o está vacío."""
    ruta = DATA / nombre
    if not ruta.exists() or not ruta.stat().st_size:
        return defecto
    try:
        return json.loads(ruta.read_text("utf-8"))
    except (OSError, ValueError) as exc:
        raise Fallo(f"No se puede leer {nombre}.") from exc


def compacto(datos: Any) -> str:
    return json.dumps(datos, ensure_ascii=False, separators=(",", ":"))


def solo(datos: dict, *claves: str) -> dict:
    return {clave: datos.get(clave) for clave in claves}


def bloque(etiqueta: str, contenido: str, atributos: str = "") -> str:
    return f"<{etiqueta}{atributos}>\n{contenido}\n</{etiqueta}>\n"


def instrucciones(nombre: str) -> str:
    return (PROMPTS / f"{nombre}-prompt.md").read_text("utf-8")


def perfil() -> str:
    ruta = DATA / "profile.md"
    contenido = ruta.read_text("utf-8").rstrip("\n") if ruta.exists() else ""
    return bloque("perfil", contenido) if contenido else "No hay perfil profesional disponible.\n"


def texto_cv(cv_id: str) -> str:
    """Texto del CV, o una cadena vacía si no contiene texto."""
    ruta = DATA / "cvs" / f"{cv_id}.pdf"
    if not re.fullmatch(r"[0-9a-f]{32}", cv_id) or not ruta.is_file():
        raise Fallo("No se encuentra el archivo del CV.")
    try:
        texto = pdf.texto(ruta)
    except Exception as exc:  # PDF dañado o protegido con contraseña
        raise Fallo("No se pudo leer el CV.") from exc
    if not texto:
        print("[aviso] Un CV no contiene texto (¿está escaneado?).")
    return texto


def preparar(nombre: str) -> Path:
    """Directorio de la última ejecución de este tipo, vacío."""
    run_dir = Path(os.environ.get("JOB_HUNTER_RUN_DIR") or RUNTIME / nombre)
    shutil.rmtree(run_dir, ignore_errors=True)
    (run_dir / "workdir").mkdir(parents=True)
    return run_dir


def motor(proveedor: str) -> Any:
    """Módulo que ejecuta esa IA: los dos tienen las mismas funciones."""
    return api if proveedor == "api" else cli


def error_de_la_ia(salida: dict) -> str:
    """El campo `error` de la respuesta, o nada. A veces la IA escribe el nulo como texto («{{null}}»)."""
    error = cli.una_linea(salida.get("error") or "")
    return "" if re.fullmatch(r"\W*(null|none)?\W*", error, re.IGNORECASE) else error


# --- Búsqueda ----------------------------------------------------------------------


def buscar(proveedor: str, modelo: str = "") -> None:
    """Si falla, results.json queda intacto."""
    ia = motor(proveedor)
    ia.comprobar(proveedor)
    cli.comprobar_modelo(modelo)
    prefs = leer("preferences.json", None)
    if not isinstance(prefs, dict):
        raise Fallo("No se puede leer preferences.json.")
    run_dir = preparar("last-run")

    prefs = {"tipos_busqueda": ["ofertas"], "portales": [{"nombre": "LinkedIn", "dominio": LINKEDIN}]} | prefs
    prefs.pop("modelos", None)
    tipos = prefs["tipos_busqueda"]
    principal = next((cv["id"] for cv in leer("cvs.json", []) if cv["principal"]), None)
    cv = texto_cv(principal) if principal else ""
    aplicadas = [solo(a["oferta"], "puesto", "empresa", "url") for a in leer("applications.json", [])[:200]]

    prompt = instrucciones("agent")
    if "publicaciones" in tipos:
        prompt += "\n" + instrucciones("publicaciones")
    prompt += f"\n---\n\nFecha de hoy: {date.today()}\n\n"
    prompt += bloque("preferences.json", json.dumps(prefs, ensure_ascii=False, indent=2)) + "\n"
    prompt += (bloque("cv.pdf", cv) if cv else "No hay CV disponible.\n") + "\n" + perfil() + "\n"
    if aplicadas:
        prompt += bloque("ya_aplicadas", compacto(aplicadas))

    dominios = set()
    if "ofertas" in tipos:
        dominios = {p["dominio"] for p in prefs["portales"]}
        # En el formato antiguo, una empresa es solo su nombre.
        dominios |= {e["web"] for e in prefs.get("empresas") or [] if isinstance(e, dict) and e.get("web")}
    if "publicaciones" in tipos:  # son de LinkedIn, aunque no se busquen ofertas en ese portal
        dominios.add(LINKEDIN)
    web = ia.web_limitada(proveedor, sorted(dominios))
    salida = ia.lanzar(proveedor, prompt, ESQUEMAS / "results.schema.json", run_dir, web, modelo)

    if not isinstance(salida, dict) or not isinstance(salida.get("ofertas"), list):
        raise Fallo(SIN_FORMATO.format(proveedor))
    ofertas = salida["ofertas"]
    if isinstance(web, Web):
        reales = [o for o in ofertas if web.ha_visto(str(o.get("url")))]
        if len(reales) < len(ofertas):
            print(f"[aviso] Ofertas descartadas porque su enlace no estaba en ninguna página: {len(ofertas) - len(reales)}")
            if not reales:
                raise Fallo("El modelo no devolvió ninguna oferta con un enlace real. Prueba con otro más capaz.")
        ofertas = reales
    print(f"[resumen] {cli.una_linea(salida.get('resumen') or '')}")
    if error := error_de_la_ia(salida):
        if not ofertas:
            raise Fallo(f"El agente no pudo completar la búsqueda: {error}")
        print(f"[aviso] {error}")

    # Sustitución atómica: la web nunca ve un archivo a medias.
    descriptor, temporal = tempfile.mkstemp(dir=DATA, prefix=".results.")
    try:
        with open(descriptor, "w", encoding="utf-8") as archivo:
            json.dump(ofertas, archivo, ensure_ascii=False, indent=2)
        os.replace(temporal, DATA / "results.json")
    except BaseException:
        Path(temporal).unlink(missing_ok=True)
        raise
    print(f"[fin] results.json generado con {len(ofertas)} ofertas")


# --- Tareas sobre los CV, el perfil y las ofertas ------------------------------------

RECOMENDAR = ("portales", "empresas")


def interviene(cv: dict, tarea: dict) -> bool:
    """Los CV que recibe cada tarea."""
    tipo = tarea["tipo"]
    if tipo in ("analisis", "evaluacion"):  # los subidos y los generados que sirvan para esa oferta
        return not cv["generado"] or cv["oferta"] in (None, tarea.get("oferta_id"))
    if tipo in ("revision", "perfil"):
        return cv["id"] == tarea["cv_id"]
    if tipo == "cv":  # el principal, por si al perfil le falta algún dato
        return cv["principal"] and not cv["generado"]
    return tipo in ("entrevista", "mejora") and not cv["generado"]


def ofertas_por_mejorar(tarea: dict, tareas: list[dict]) -> list[dict]:
    """Las ofertas con los requisitos de su análisis o, si ha fallado, con los datos de la búsqueda."""
    analisis = {t["oferta_id"]: t["resultado"] for t in tareas if t["tipo"] == "analisis" and t.get("resultado")}
    ofertas = []
    for elegida in tarea["ofertas"]:
        datos = {"oferta_id": elegida["oferta_id"]} | solo(elegida["oferta"], "puesto", "empresa")
        if previo := analisis.get(elegida["oferta_id"]):
            claves = ("requisito", "obligatorio", "estado", "detalle", "impacto")
            datos["compatibilidad_previa"] = previo["compatibilidad_perfil"]
            datos["requisitos"] = [solo(r, *claves) for r in previo["requisitos"]]
        else:
            datos["compatibilidad_previa"] = elegida["oferta"]["compatibilidad"]
            datos |= solo(elegida["oferta"], "tecnologias", "requisitos_faltantes", "motivo_compatibilidad")
        ofertas.append(datos)
    return ofertas


def prompt_de_tarea(tarea: dict, tareas: list[dict]) -> str:
    tipo, oferta = tarea["tipo"], tarea.get("oferta")
    # Una evaluación incluye un análisis completo.
    prompt = instrucciones("analisis") + "\n" if tipo == "evaluacion" else ""
    prompt += instrucciones(tipo) + f"\n---\n\nFecha de hoy: {date.today()}\n\n"
    if oferta:
        prompt += bloque("oferta", compacto({k: v for k, v in oferta.items() if k not in ("id", "estado")})) + "\n"
    elif tipo != "mejora":
        prompt += "No hay oferta concreta.\n\n"

    if tipo == "cv" and tarea.get("oferta_id"):
        # El análisis previo, si lo hay, aporta los requisitos completos de la oferta.
        for t in tareas:
            if t["tipo"] == "analisis" and t.get("oferta_id") == tarea["oferta_id"] and t.get("resultado"):
                requisitos = [solo(r, "requisito", "obligatorio") for r in t["resultado"]["requisitos"]]
                prompt += bloque("requisitos_de_la_oferta", compacto(requisitos)) + "\n"
    if tipo == "evaluacion":
        moneda = leer("preferences.json", {}).get("moneda") or "EUR"
        prompt += f"Moneda del candidato: {moneda}\n\n"
        if tarea.get("texto"):
            prompt += bloque("texto_de_la_oferta", tarea["texto"]) + "\n"

    if tipo in RECOMENDAR:  # abre webs cualesquiera: no recibe datos personales
        claves = ("puestos", "ubicaciones", "nivel_experiencia", "tecnologias_preferidas", "filtro_personalizado")
        return prompt + bloque("busca", compacto(solo(leer("preferences.json", {}), *claves))) + "\n"
    if tipo == "mejora":
        prompt += bloque("ofertas", "\n".join(compacto(o) for o in ofertas_por_mejorar(tarea, tareas))) + "\n"
    prompt += perfil() + "\n"
    if tipo == "entrevista":
        claves = ("puestos", "nivel_experiencia", "tecnologias_preferidas")
        prompt += bloque("busca", compacto(solo(leer("preferences.json", {}), *claves))) + "\n"
    if tipo in ("entrevista", "mejora"):
        if borrador := (tarea.get("resultado") or {}).get("perfil"):
            prompt += bloque("borrador", borrador) + "\n"
        respuestas = [r | {"respuesta": r["respuesta"] or "(sin responder)"} for r in tarea["respuestas"]]
        prompt += bloque("respuestas", compacto(respuestas)) + "\n"
    return prompt


def tarea(proveedor: str, tarea_id: str = "", modelo: str = "") -> None:
    if not re.fullmatch(r"[0-9a-f]{32}", tarea_id):
        raise Fallo("Identificador de tarea no válido.")
    tareas = leer("tasks.json", [])
    datos = next((t for t in tareas if t["id"] == tarea_id), None)
    if datos is None:
        raise Fallo("La tarea no está en tasks.json.")
    tipo = datos["tipo"]
    if tipo == "diagnostico":  # no usa ninguna IA
        print(f"RESULTADO: {compacto(cli.diagnostico())}")
        return
    ia = motor(proveedor)
    ia.comprobar(proveedor)
    cli.comprobar_modelo(modelo)
    if tipo == "conexion":
        print(f"RESULTADO: {compacto(api.probar())}")
        return
    if tipo == "chrome":
        comprobar_chrome(modelo)
        return
    esquema = ESQUEMAS / f"{tipo}.schema.json"
    if not re.fullmatch(r"[a-z]+", tipo) or not esquema.is_file():
        raise Fallo("Tipo de tarea no admitido.")

    run_dir = preparar("last-task")
    prompt = prompt_de_tarea(datos, tareas)
    for cv in leer("cvs.json", []):
        if not interviene(cv, datos):
            continue
        texto = texto_cv(cv["id"])
        if texto:
            prompt += bloque("cv", texto, f' id="{cv["id"]}"') + "\n"
        elif tipo in ("revision", "perfil"):
            raise Fallo(
                "El CV no contiene texto, probablemente porque está escaneado. "
                "Utiliza un PDF con texto seleccionable."
            )

    # Plantilla: un CV de referencia del que se imita la estructura y el aspecto.
    imagenes: list[Path] = []
    plantilla = DATA / "plantilla.pdf"
    if tipo == "cv" and plantilla.exists():
        texto = ""
        try:
            texto = pdf.texto(plantilla)
            imagenes = pdf.imagenes(plantilla, run_dir)
        except Exception:
            print("[aviso] No se puede ver el aspecto de la plantilla; se usa solo su texto.")
        prompt += bloque("plantilla", texto, f' paginas_en_imagen="{len(imagenes)}"') + "\n"
        print("[inicio] Se imita el formato de la plantilla")

    if tipo == "evaluacion":
        completo = json.loads(esquema.read_text("utf-8"))
        completo["properties"]["analisis"] = json.loads((ESQUEMAS / "analisis.schema.json").read_text("utf-8"))
        completo["required"].append("analisis")
        esquema = run_dir / "esquema.json"
        esquema.write_text(json.dumps(completo, ensure_ascii=False), "utf-8")

    # Consultan la web el análisis y la evaluación, para leer la oferta, y las recomendaciones.
    extra = ia.sin_web(proveedor)
    if tipo in ("analisis", "evaluacion"):
        enlace = re.match(r"https://(?:www\.)?([^/:?#]+)", (datos.get("oferta") or {}).get("url") or "")
        if not enlace:
            raise Fallo("La oferta no tiene un enlace válido.")
        host = enlace[1]
        # La misma oferta se puede leer en la web de cualquier país.
        web = ia.web_limitada(proveedor, [LINKEDIN if host.endswith(f".{LINKEDIN}") else host])
        if not datos.get("texto"):  # con el texto pegado no hace falta abrir nada
            extra = web
    elif tipo in RECOMENDAR:
        extra = ia.web_abierta(proveedor)

    salida = ia.lanzar(proveedor, prompt, esquema, run_dir, extra, modelo, imagenes)
    if not isinstance(salida, dict):
        raise Fallo(SIN_FORMATO.format(proveedor))
    if error := error_de_la_ia(salida):
        raise Fallo(error)
    print(f"RESULTADO: {compacto(salida)}")


# --- Candidatura -------------------------------------------------------------------

# Solo las herramientas de Chrome necesarias: sin JavaScript, shell ni archivos.
CHROME = (
    "tabs_context_mcp", "tabs_create_mcp", "navigate", "read_page", "get_page_text",
    "find", "form_input", "computer", "file_upload",
    "list_connected_browsers", "select_browser", "switch_browser",
)  # fmt: skip
NAVEGADOR = "navegador.json"  # el Chrome que eligió la persona cuando había varios conectados


def elegir_navegador() -> str:
    """Parte del prompt que dice qué Chrome usar."""
    texto = "\n" + instrucciones("navegador")
    if elegido := leer(NAVEGADOR, None):
        texto += "\n" + bloque("chrome_elegido_por_el_usuario", compacto(elegido))
    return texto


def recordar_navegador(salida: dict, run_dir: Path) -> None:
    """Guarda la elección, para no preguntar en cada oferta. Solo si de verdad se ha preguntado."""
    navegador = salida.get("navegador")
    if not isinstance(navegador, dict) or not re.fullmatch(r"[\w-]{8,64}", str(navegador.get("id"))):
        return
    if not cli.ha_usado(run_dir, f"{cli.CHROME}switch_browser"):
        return
    datos = {"id": navegador["id"], "nombre": cli.una_linea(navegador.get("nombre") or "Chrome")[:80]}
    (DATA / NAVEGADOR).write_text(compacto(datos), "utf-8")


def comprobar_chrome(modelo: str) -> None:
    """Comprueba que Claude llega al Chrome de la persona, sin abrir ninguna página."""
    run_dir = preparar("last-task")
    herramientas = ("list_connected_browsers", "select_browser", "switch_browser")
    permitidas = ",".join(f"{cli.CHROME}{h}" for h in herramientas)
    extra = ["--safe-mode", "--chrome", "--tools", "ToolSearch", "--allowedTools", permitidas]
    prompt = instrucciones("chrome") + elegir_navegador()
    salida = cli.lanzar("claude", prompt, ESQUEMAS / "chrome.schema.json", run_dir, extra, modelo)
    if not isinstance(salida, dict):
        raise Fallo(SIN_FORMATO.format("claude"))
    recordar_navegador(salida, run_dir)
    if error := error_de_la_ia(salida):
        raise Fallo(error)
    if not (nombre := cli.una_linea(salida.get("nombre") or "").strip()):
        raise Fallo("No hay ningún Chrome conectado a esta cuenta.")
    print(f"RESULTADO: {compacto({'nombre': nombre[:80]})}")


def candidatura(oferta_id: str = "", modelo: str = "") -> None:
    """Prepara la candidatura en el Chrome del usuario, con Claude Code y sin enviarla."""
    if not re.fullmatch(r"[0-9]{6,20}|[0-9a-f]{16}", oferta_id):
        raise Fallo("Identificador de oferta no válido.")
    cli.comprobar("claude")
    cli.comprobar_modelo(modelo)
    datos = next((a for a in leer("applications.json", []) if a["id"] == oferta_id), None)
    if datos is None:
        raise Fallo(f"La oferta {oferta_id} no está en applications.json.")
    oferta = solo(datos["oferta"], "puesto", "empresa", "ubicacion", "portal", "url")
    if not (oferta["url"] or "").startswith("https://"):
        raise Fallo("La oferta no tiene un enlace válido.")

    run_dir = preparar("last-apply")
    cv_id = (datos.get("cv") or {}).get("id") or ""
    texto = texto_cv(cv_id)
    # La empresa ve el nombre del archivo, y el agente solo tiene acceso a esta copia.
    archivo = next((cv["archivo"] for cv in leer("cvs.json", []) if cv["id"] == cv_id), "")
    nombre = re.sub(r"[\W_]+", "-", archivo.removesuffix(".pdf"))[:80].strip("-")
    carpeta = run_dir / "cv"
    carpeta.mkdir()
    adjunto = carpeta / f"{nombre or 'CV'}.pdf"
    shutil.copyfile(DATA / "cvs" / f"{cv_id}.pdf", adjunto)

    prompt = instrucciones("apply") + elegir_navegador() + f"\n---\n\nURL de la oferta: {oferta['url']}\n"
    prompt += f"Archivo que debes adjuntar: {adjunto}\n\n"
    prompt += bloque("oferta", json.dumps(oferta, ensure_ascii=False, indent=2)) + "\n"
    prompt += bloque("cv.pdf", texto or "(sin texto legible)")

    print(f"[inicio] Preparando la candidatura {oferta_id} en Chrome")
    permitidas = ",".join(f"{cli.CHROME}{h}" for h in CHROME)
    extra = [
        "--safe-mode", "--chrome", "--add-dir", str(carpeta), "--tools", "ToolSearch", "--allowedTools", permitidas,
    ]  # fmt: skip
    salida = cli.lanzar("claude", prompt, ESQUEMAS / "apply.schema.json", run_dir, extra, modelo)
    if not isinstance(salida, dict) or not isinstance(salida.get("pendientes"), list):
        raise Fallo(SIN_FORMATO.format("claude"))
    recordar_navegador(salida, run_dir)
    if error := error_de_la_ia(salida):
        raise Fallo(error)
    resultado = {
        "estado": salida.get("estado"),
        "resumen": (salida.get("resumen") or "")[:1500],
        "pendientes": [p[:160] for p in salida["pendientes"][:12]],
    }
    print(f"RESULTADO: {compacto(resultado)}")


ORDENES = {"buscar": buscar, "tarea": tarea, "candidatura": candidatura}


def main(argumentos: list[str]) -> int:
    salida_utf8()
    os.umask(0o077)
    if not argumentos or argumentos[0] not in ORDENES or not 2 <= len(argumentos) <= 4:
        print(__doc__)
        return 2
    try:
        ORDENES[argumentos[0]](*argumentos[1:])
    except Fallo as exc:
        print(f"ERROR: {exc}")
        return 1
    except Exception as exc:
        import traceback

        traceback.print_exc()
        print(f"ERROR: Fallo interno del ejecutor: {type(exc).__name__}: {cli.una_linea(exc)}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
