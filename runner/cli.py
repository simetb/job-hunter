"""Invocación de las CLI de IA (Claude Code y Codex) y traducción de sus eventos a un registro legible.

Nunca reciben shell, lectura de archivos, los MCP del usuario ni su configuración personal. Las
herramientas adicionales se indican en cada llamada.
"""

import base64
import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

from sistema import ROOT

ESPERA = ROOT / "runner" / "espera_mcp.py"
SESION = {
    "claude": (["auth", "status"], "claude auth login"),
    "codex": (["login", "status"], "codex login"),
}


PAQUETES = {"claude": "@anthropic-ai", "codex": "@openai"}


class Fallo(Exception):
    """Error que se muestra tal cual a la persona."""


def entorno() -> dict[str, str]:
    """Si la aplicación se arrancó desde una sesión de Claude Code, evita que la nueva ejecución se
    considere parte de ella. No afecta a la autenticación."""
    ajenas = {"CLAUDECODE", "CLAUDE_CODE_CHILD_SESSION", "CLAUDE_CODE_SESSION_ID", "CLAUDE_CODE_ENTRYPOINT"}
    return {k: v for k, v in os.environ.items() if k not in ajenas} | {"CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"}


def localizar(proveedor: str) -> str | None:
    """Ruta del programa. En Windows, npm instala un `.cmd` que pasa por cmd.exe, que altera las
    comillas de los argumentos: se busca el ejecutable que hay detrás."""
    ruta = shutil.which(proveedor)
    if not ruta or Path(ruta).suffix.lower() not in (".cmd", ".bat"):
        return ruta
    paquetes = Path(ruta).parent / "node_modules" / PAQUETES[proveedor]
    ejecutable = next(paquetes.rglob(f"{proveedor}.exe"), None)
    if not ejecutable:
        raise Fallo(f"No se encuentra el ejecutable de '{proveedor}'. Instálalo con su instalador para Windows.")
    return str(ejecutable)


def comprobar(proveedor: str) -> str:
    """Ruta de la CLI, si está instalada y tiene la sesión iniciada."""
    if proveedor not in SESION:
        raise Fallo(f"Proveedor no admitido: '{proveedor}'. Usa claude o codex.")
    ruta = localizar(proveedor)
    if not ruta:
        raise Fallo(f"La CLI '{proveedor}' no está instalada o no está en el PATH.")
    estado, inicio = SESION[proveedor]
    r = subprocess.run([ruta, *estado], env=entorno(), stdin=subprocess.DEVNULL, capture_output=True, check=False)
    if r.returncode != 0:
        raise Fallo(f"La CLI '{proveedor}' no tiene una sesión iniciada. Ejecuta: {inicio}")
    return ruta


def diagnostico() -> dict[str, Any]:
    """Qué agentes hay instalados y si tienen la sesión iniciada. No consume cuota."""
    agentes = {}
    for proveedor, (estado, _) in SESION.items():
        datos: dict[str, Any] = {"version": None, "sesion": False, "problema": None}
        agentes[proveedor] = datos
        try:
            if not (ruta := localizar(proveedor)):
                continue
            opciones = {"env": entorno(), "stdin": subprocess.DEVNULL, "capture_output": True, "timeout": 30}
            version = subprocess.run([ruta, "--version"], check=False, **opciones)
            texto = version.stdout.decode("utf-8", "replace")
            numero = re.search(r"\d+(\.\d+)+", texto)
            if version.returncode != 0 or not texto.strip():
                datos["problema"] = f"Está instalado, pero no se puede ejecutar (código {version.returncode})."
                continue
            datos["version"] = numero[0] if numero else una_linea(texto).strip()[:60]
            datos["sesion"] = subprocess.run([ruta, *estado], check=False, **opciones).returncode == 0
        except Fallo as exc:
            datos["problema"] = str(exc)
        except subprocess.TimeoutExpired:
            datos["problema"] = "No responde. Ejecútalo una vez desde un terminal para comprobar qué ocurre."
        except OSError as exc:
            datos["problema"] = f"No se puede ejecutar: {exc}"
    sistema = {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux")
    return {"sistema": sistema, "agentes": agentes}


def comprobar_modelo(modelo: str) -> str:
    """Vacío: el predeterminado de la CLI o de la IA externa."""
    if modelo and not re.fullmatch(r"[A-Za-z0-9@][\[\]A-Za-z0-9._:/@-]{0,119}", modelo):
        raise Fallo("Nombre de modelo no válido.")
    return modelo


# --- Acceso a la web -------------------------------------------------------------


def _web(proveedor: str, permisos_claude: str) -> list[str]:
    """Con web tienen además `esperar`, una pausa de 10 s para los límites de peticiones (429)."""
    if proveedor == "codex":
        # No permite limitar los dominios: consulta una copia indexada, no las webs.
        # Una cadena JSON es también una cadena TOML válida, con las barras de Windows escapadas.
        return [
            "--config", "web_search=live",
            "--config", f"mcp_servers.espera.command={json.dumps(sys.executable)}",
            "--config", f"mcp_servers.espera.args={json.dumps([str(ESPERA)])}",
        ]  # fmt: skip
    # --safe-mode desactivaría cualquier servidor MCP: se aísla con opciones equivalentes.
    servidor = {"mcpServers": {"espera": {"command": sys.executable, "args": [str(ESPERA)]}}}
    return [
        "--restricted", "--setting-sources", "", "--disable-slash-commands",
        "--mcp-config", json.dumps(servidor),
        "--tools", "WebSearch,WebFetch",
        "--allowedTools", f"WebSearch,mcp__espera__esperar,{permisos_claude}",
        "--disallowedTools", "WebFetch(domain:localhost),WebFetch(domain:127.0.0.1)",
    ]  # fmt: skip


def web_limitada(proveedor: str, dominios: Iterable[str]) -> list[str]:
    """Claude solo podrá abrir estas webs y sus subdominios."""
    permisos = []
    for dominio in dominios:
        if not re.fullmatch(r"([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,24}", dominio):
            raise Fallo(f"Dominio no válido: {dominio}")
        permisos += [f"WebFetch(domain:{dominio})", f"WebFetch(domain:*.{dominio})"]
    if not permisos:
        raise Fallo("No hay ningún portal en el que buscar.")
    return _web(proveedor, ",".join(permisos))


def web_abierta(proveedor: str) -> list[str]:
    """Solo para tareas que no reciben datos personales."""
    return _web(proveedor, "WebFetch")


def sin_web(proveedor: str) -> list[str]:
    return ["--config", "web_search=disabled"] if proveedor == "codex" else ["--safe-mode", "--tools", ""]


# --- Ejecución -------------------------------------------------------------------


def _orden(proveedor: str, esquema: Path, run_dir: Path, extra: list[str]) -> list[str]:
    if proveedor == "claude":
        return [
            "--print",
            "--strict-mcp-config", "--no-session-persistence",
            "--permission-mode", "dontAsk",
            "--output-format", "stream-json", "--verbose",
            "--json-schema", json.dumps(json.loads(esquema.read_text("utf-8")), ensure_ascii=False),
            *extra,
        ]  # fmt: skip
    return [
        "exec",
        "--ephemeral", "--ignore-user-config", "--ignore-rules", "--skip-git-repo-check",
        "--sandbox", "read-only",
        "--disable", "shell_tool", "--disable", "unified_exec", "--disable", "apps", "--disable", "plugins",
        "--config", "approval_policy=never",
        "--output-schema", str(esquema), "--output-last-message", str(run_dir / "output.json"),
        "--json", *extra, "-",
    ]  # fmt: skip


def _entrada_con_imagenes(prompt: str, imagenes: list[Path]) -> str:
    """Mensaje de entrada de Claude. Las imágenes van dentro: el agente no lee archivos."""
    contenido: list[dict] = [{"type": "text", "text": prompt}]
    for imagen in imagenes:
        datos = base64.b64encode(imagen.read_bytes()).decode()
        contenido.append({"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": datos}})
    return json.dumps({"type": "user", "message": {"role": "user", "content": contenido}}, ensure_ascii=False)


def lanzar(
    proveedor: str,
    prompt: str,
    esquema: Path,
    run_dir: Path,
    extra: list[str],
    modelo: str = "",
    imagenes: list[Path] | None = None,
) -> Any:
    """Ejecuta la CLI, muestra su progreso y devuelve la respuesta, o None si no es un JSON.

    Deja en `run_dir` el prompt, los eventos y stderr, para diagnosticar fallos.
    """
    ruta = localizar(proveedor) or proveedor
    salida = run_dir / "output.json"
    entrada = run_dir / "prompt.md"
    entrada.write_text(prompt, "utf-8", newline="\n")
    if modelo:
        extra = ["--model", modelo, *extra]
    if imagenes and proveedor == "claude":
        entrada = run_dir / "entrada.jsonl"
        entrada.write_text(_entrada_con_imagenes(prompt, imagenes) + "\n", "utf-8", newline="\n")
        extra = ["--input-format", "stream-json", *extra]
    elif imagenes:
        extra = [*(f"--image={i}" for i in imagenes), *extra]

    version = subprocess.run(
        [ruta, "--version"], env=entorno(), stdin=subprocess.DEVNULL, capture_output=True, text=True,
        encoding="utf-8", errors="replace", check=False,
    ).stdout.strip()  # fmt: skip
    print(f"[inicio] Lanzando {version.splitlines()[0] if version else proveedor}, modelo {modelo or 'predeterminado'}")

    error = None
    stderr = run_dir / "stderr.log"
    with (
        open(entrada, "rb") as stdin,
        open(stderr, "wb") as fallos,
        open(run_dir / "events.jsonl", "w", encoding="utf-8", newline="\n") as eventos,
        subprocess.Popen(
            [ruta, *_orden(proveedor, esquema, run_dir, extra)],
            cwd=run_dir / "workdir", env=entorno(), stdin=stdin, stdout=subprocess.PIPE, stderr=fallos,
            text=True, encoding="utf-8", errors="replace",
        ) as proceso,
    ):  # fmt: skip
        for linea in proceso.stdout:  # type: ignore[union-attr]
            eventos.write(linea)
            try:
                evento = json.loads(linea)
            except ValueError:
                continue
            if not isinstance(evento, dict):
                continue
            try:
                for texto in _REGISTRO[proveedor](evento):
                    print(texto)
            except (AttributeError, KeyError, TypeError) as exc:
                # El formato cambia entre versiones de la CLI: un detalle del registro no detiene el trabajo.
                print(f"[aviso] No se pudo mostrar un evento de {proveedor}: {una_linea(exc)}")
            if proveedor == "codex" and evento.get("type") == "turn.failed":
                error = evento["error"]["message"]
            if proveedor == "claude" and evento.get("type") == "result":
                if evento.get("is_error") or evento.get("subtype") != "success":
                    error = evento.get("result") or evento.get("subtype")
                if evento.get("structured_output") is not None:
                    salida.write_text(json.dumps(evento["structured_output"], ensure_ascii=False), "utf-8")

    lineas = stderr.read_text("utf-8", errors="replace").splitlines()
    for linea in lineas[-50:]:
        print(f"[stderr] {linea}")
    if proceso.returncode != 0 or error:
        motivo = error or (lineas[-1] if lineas else "")
        raise Fallo(f"{proveedor} terminó con código {proceso.returncode}: {una_linea(motivo)}")
    try:
        return json.loads(salida.read_text("utf-8"))
    except (OSError, ValueError):
        return None


def ha_usado(run_dir: Path, herramienta: str) -> bool:
    """Si Claude llamó a esa herramienta en la ejecución y no falló."""
    llamadas, fallidas = set(), set()
    for linea in (run_dir / "events.jsonl").read_text("utf-8").splitlines():
        try:
            contenido = json.loads(linea)["message"]["content"]
        except (ValueError, KeyError, TypeError):
            continue
        for parte in contenido if isinstance(contenido, list) else []:
            if not isinstance(parte, dict):
                continue
            if parte.get("type") == "tool_use" and parte.get("name") == herramienta:
                llamadas.add(parte.get("id"))
            elif parte.get("type") == "tool_result" and parte.get("is_error"):
                fallidas.add(parte.get("tool_use_id"))
    return bool(llamadas - fallidas)


# --- Registro legible ------------------------------------------------------------


def una_linea(texto: Any) -> str:
    return re.sub(r"\s+", " ", str(texto))


def _corta(texto: Any) -> str:
    return una_linea(texto or "")[:500]


def _parrafos(texto: str) -> Iterator[str]:
    return (f"[agente] {linea[:1000]}" for linea in texto.split("\n") if linea.strip())


ESPERANDO = "[espera] El portal limita las peticiones: pausa de 10 segundos"
CHROME = "mcp__claude-in-chrome__"
# La web muestra un aviso mientras esta sea la última línea.
ELIGE_CHROME = "[elegir] Hay varios Chrome conectados: pulsa «Conectar» en el que quieras utilizar"
_AVISO = re.compile(r"Browser extension is not|The server returned HTTP|Error|<tool_use_error>")


def _registro_claude(evento: dict) -> Iterator[str]:
    tipo = evento.get("type")
    if tipo == "system" and evento.get("subtype") == "init":
        yield f"[inicio] Claude Code, modelo {evento.get('model')}"
        return
    if tipo == "system" and evento.get("subtype") == "permission_denied":
        yield f"[aviso] Herramienta no permitida: {_corta(evento.get('tool_name')).removeprefix(CHROME)}"
        return
    mensaje = evento.get("message")  # en otros eventos es un texto
    contenido = mensaje.get("content") if isinstance(mensaje, dict) else None
    if tipo not in ("assistant", "user") or not isinstance(contenido, list):
        return
    for parte in contenido:
        if not isinstance(parte, dict):  # texto suelto
            continue
        clase, nombre, datos = parte.get("type"), parte.get("name", ""), parte.get("input") or {}
        if tipo == "user":
            if clase == "tool_result":
                texto = parte.get("content") or ""
                if isinstance(texto, list):
                    texto = " ".join(t if isinstance(t, str) else t.get("text") or "" for t in texto)
                if _AVISO.match(str(texto)):
                    yield f"[aviso] {_corta(texto)}"
        elif clase == "text":
            yield from _parrafos(parte["text"])
        elif clase != "tool_use":
            continue
        elif nombre == "WebSearch":
            yield f"[buscar] {_corta(datos.get('query'))}"
        elif nombre == "WebFetch":
            yield f"[abrir] {_corta(datos.get('url'))}"
        elif nombre == "mcp__espera__esperar":
            yield ESPERANDO
        elif nombre == f"{CHROME}switch_browser":
            yield ELIGE_CHROME
        elif nombre.startswith(CHROME):
            detalle = datos.get("url") or datos.get("action") or datos.get("query")
            yield f"[chrome] {nombre.removeprefix(CHROME)} {_corta(detalle)}"


def _registro_codex(evento: dict) -> Iterator[str]:
    tipo, item = evento.get("type"), evento.get("item") or {}
    clase = item.get("type")
    if tipo == "thread.started":
        yield "[inicio] Codex CLI"
    elif tipo == "error":
        yield f"[aviso] {_corta(evento.get('message'))}"
    elif tipo == "item.started" and clase == "mcp_tool_call" and item.get("tool") == "esperar":
        yield ESPERANDO
    elif tipo != "item.completed":
        return
    elif clase == "agent_message":
        if not item["text"].startswith("{"):
            yield from _parrafos(item["text"])
    elif clase == "error":
        yield f"[aviso] {_corta(item.get('message'))}"
    elif clase == "web_search":
        accion = item.get("action") or {}
        if accion.get("type") == "open_page":
            yield f"[abrir] {_corta(accion.get('url') or item.get('query'))}"
        elif accion.get("type") == "search":
            yield f"[buscar] {_corta(accion.get('query') or ' | '.join(accion.get('queries') or []))}"
        else:
            for resultado in item.get("results") or []:
                if resultado.get("url"):
                    yield f"[abrir] {_corta(resultado['url'])}"


_REGISTRO = {"claude": _registro_claude, "codex": _registro_codex}
