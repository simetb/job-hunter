"""IA externa con una API compatible con la de OpenAI: un servicio de pago o un modelo en este equipo.

Ofrece las mismas funciones que `cli.py`. Aquí no hay un agente que traiga sus herramientas: la única
que recibe el modelo, y solo en los trabajos que consultan la web, es `abrir_pagina`.
"""

import base64
import json
import re
import time
import urllib.error
import urllib.request
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

import web
from cli import ESPERANDO, Fallo, _parrafos, una_linea
from sistema import DATA, ROOT

CONFIG = DATA / "ia-externa.json"
MAX_PAGINAS = 40  # cada una se reenvía en las llamadas siguientes: limita el gasto
MAX_CORRECCIONES = 2
ESPERA_LLAMADA_S = 600
ABRIR = {
    "type": "function",
    "function": {
        "name": "abrir_pagina",
        "description": "Abre una página web pública y devuelve su texto con los enlaces.",
        "parameters": {
            "type": "object",
            "required": ["url"],
            "properties": {
                "url": {"type": "string", "description": "Dirección completa, con https://"},
                "parte": {"type": "integer", "description": "Para seguir leyendo una página larga: 2, 3…"},
            },
        },
    },
}


def configuracion() -> dict[str, str]:
    try:
        datos = json.loads(CONFIG.read_text("utf-8"))
        return {"direccion": datos["direccion"], "modelo": datos["modelo"], "clave": datos.get("clave") or ""}
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise Fallo("No hay ninguna IA externa configurada. Añádela en «Ajustes».") from exc


def comprobar(_: str = "api") -> None:
    configuracion()


# --- Acceso a la web, con las mismas funciones que cli.py ----------------------------


def web_limitada(_: str, dominios: Iterable[str]) -> web.Web:
    return web.Web(dominios)


def web_abierta(_: str) -> web.Web:
    return web.Web(None)


def sin_web(_: str) -> None:
    return None


# --- Llamadas ------------------------------------------------------------------------


class NoAdmitido(Fallo):
    """El servicio rechaza el contenido de la petición (400 o 422)."""


class _SinRedirecciones(urllib.request.HTTPRedirectHandler):
    """Una redirección reenviaría la clave y los datos a otra dirección."""

    def redirect_request(self, *_: Any) -> None:
        return None


_ABRIDOR = urllib.request.build_opener(_SinRedirecciones)


def _motivo(exc: urllib.error.HTTPError) -> str:
    cuerpo = exc.read(20_000).decode("utf-8", "replace")
    try:
        datos = json.loads(cuerpo)
        datos = datos[0] if isinstance(datos, list) else datos
        error = datos.get("error", datos)
        cuerpo = error.get("message") or cuerpo if isinstance(error, dict) else error
    except (ValueError, AttributeError, IndexError):
        pass
    return una_linea(cuerpo)[:400]


def _llamar(config: dict[str, str], cuerpo: dict) -> dict:
    """Una respuesta del modelo. Espera y reintenta si el servicio está saturado."""
    cabeceras = {"Content-Type": "application/json", "User-Agent": web.AGENTE}
    if config["clave"]:
        cabeceras["Authorization"] = f"Bearer {config['clave']}"
    peticion = urllib.request.Request(
        f"{config['direccion']}/chat/completions", json.dumps(cuerpo).encode(), cabeceras
    )
    for intento in range(4):
        try:
            with _ABRIDOR.open(peticion, timeout=ESPERA_LLAMADA_S) as respuesta:
                datos = json.loads(respuesta.read())
            if isinstance(datos, dict) and datos.get("error"):  # algunos servicios responden 200 con un error
                raise Fallo(f"La IA externa devolvió un error: {una_linea(datos['error'])[:400]}")
            if not isinstance(datos["choices"][0]["message"], dict):
                raise TypeError
            return datos
        except urllib.error.HTTPError as exc:
            motivo = _motivo(exc)
            if config["clave"]:
                motivo = motivo.replace(config["clave"], "***")
            if exc.code in (400, 422):
                raise NoAdmitido(f"La IA externa rechazó la petición: {motivo}") from exc
            if exc.code in (401, 403):
                raise Fallo(f"La IA externa no acepta la clave o no da acceso al modelo: {motivo}") from exc
            if exc.code == 404:
                raise Fallo(f"La dirección o el modelo no existen en la IA externa: {motivo}") from exc
            if (exc.code != 429 and exc.code < 500) or intento == 3:
                raise Fallo(f"La IA externa respondió con un error {exc.code}: {motivo}") from exc
            print(f"[espera] La IA externa respondió {exc.code}: pausa de {10 * (intento + 1)} segundos")
            time.sleep(10 * (intento + 1))
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise Fallo("La dirección no responde como una API compatible con la de OpenAI.") from exc
        except OSError as exc:
            raise Fallo(f"No se puede conectar con la IA externa: {getattr(exc, 'reason', exc)}") from exc
    raise AssertionError


def probar() -> dict[str, Any]:
    """Comprueba la clave, el modelo y si sabe usar herramientas, que hacen falta para buscar."""
    config = configuracion()
    herramienta = {
        "type": "function",
        "function": {
            "name": "confirmar",
            "description": "Confirma que la conexión funciona.",
            "parameters": {"type": "object", "properties": {}},
        },
    }
    mensajes = [{"role": "user", "content": "Llama a la herramienta `confirmar`."}]
    cuerpo = {"model": config["modelo"], "messages": mensajes}
    print(f"[inicio] IA externa, modelo {config['modelo']}")
    try:
        datos = _llamar(config, cuerpo | {"tools": [herramienta]})
    except NoAdmitido as exc:
        print(f"[aviso] {exc}")
        _llamar(config, cuerpo)
        return {"modelo": config["modelo"], "herramientas": False}
    return {"modelo": config["modelo"], "herramientas": bool(datos["choices"][0]["message"].get("tool_calls"))}


# --- Respuesta con el formato pedido ---------------------------------------------------

_TIPOS = {"object": dict, "array": list, "string": str, "boolean": bool, "integer": int, "number": (int, float)}


def _es(valor: Any, tipo: str) -> bool:
    if tipo == "null":
        return valor is None
    return isinstance(valor, _TIPOS[tipo]) and (tipo == "boolean" or not isinstance(valor, bool))


def errores(valor: Any, esquema: dict, ruta: str = "respuesta") -> Iterator[str]:
    """Lo que incumple el esquema. Completa los nulos que falten y quita los campos que sobren."""
    tipos = esquema.get("type", [])
    tipos = [tipos] if isinstance(tipos, str) else tipos
    if tipos and not any(_es(valor, t) for t in tipos):
        yield f"{ruta} debe ser {' o '.join(tipos)}"
        return
    if "enum" in esquema and valor not in esquema["enum"]:
        yield f"{ruta} debe ser uno de {esquema['enum']}"
    if isinstance(valor, dict) and "properties" in esquema:
        propiedades = esquema["properties"]
        for sobra in valor.keys() - propiedades.keys():
            del valor[sobra]
        for clave in esquema.get("required", []):
            if clave not in valor:
                if "null" not in propiedades[clave].get("type", []):
                    yield f"falta {ruta}.{clave}"
                    continue
                valor[clave] = None
        for clave, contenido in valor.items():
            yield from errores(contenido, propiedades[clave], f"{ruta}.{clave}")
    if isinstance(valor, list) and "items" in esquema:
        for i, elemento in enumerate(valor):
            yield from errores(elemento, esquema["items"], f"{ruta}[{i}]")


def extraer(texto: str) -> Any:
    """El objeto JSON de la respuesta, aunque venga con razonamiento, comentarios o un bloque de código."""
    texto = re.sub(r"<think>.*?</think>", "", texto, flags=re.DOTALL)
    inicio, fin = texto.find("{"), texto.rfind("}")
    if inicio < 0 or fin < inicio:
        raise ValueError("no hay ningún objeto JSON")
    return json.loads(texto[inicio : fin + 1], strict=False)


def _texto(mensaje: dict) -> str:
    contenido = mensaje.get("content") or ""
    if isinstance(contenido, list):
        contenido = "".join(p.get("text") or "" for p in contenido if isinstance(p, dict))
    return str(contenido)


def _usar_herramienta(llamada: dict, navegador: web.Web) -> str:
    try:
        funcion = llamada["function"]
        datos = json.loads(funcion.get("arguments") or "{}")
        if funcion["name"] != "abrir_pagina" or not isinstance(datos, dict):
            return "Error: esa herramienta no existe. Solo puedes usar abrir_pagina."
        url, parte = str(datos.get("url") or ""), int(datos.get("parte") or 1)
    except (KeyError, TypeError, ValueError):
        return "Error: los argumentos no son válidos."
    if navegador.abiertas >= MAX_PAGINAS:
        return "Error: se ha alcanzado el máximo de páginas. Responde ya con lo que has leído."
    print(f"[abrir] {una_linea(url)[:500]}")
    try:
        return navegador.abrir(url, parte, al_esperar=lambda: print(ESPERANDO))
    except web.NoDisponible as exc:
        print(f"[aviso] {exc}")
        return f"Error: {exc}"


def lanzar(
    _: str,
    prompt: str,
    esquema: Path,
    run_dir: Path,
    navegador: web.Web | None,
    modelo: str = "",
    imagenes: list[Path] | None = None,
) -> Any:
    """Igual que `cli.lanzar`: muestra el progreso y devuelve la respuesta, o None si no es válida."""
    config = configuracion()
    modelo = modelo or config["modelo"]
    formato = json.loads(esquema.read_text("utf-8"))
    if navegador:
        prompt += "\n" + (ROOT / "prompts" / "api-prompt.md").read_text("utf-8")
    prompt += (
        "\nTu respuesta final es únicamente un objeto JSON, sin texto alrededor, que cumple este esquema:\n"
        f"<esquema>\n{json.dumps(formato, ensure_ascii=False)}\n</esquema>\n"
    )
    (run_dir / "prompt.md").write_text(prompt, "utf-8", newline="\n")
    print(f"[inicio] IA externa, modelo {modelo}")

    contenido: Any = prompt
    if imagenes:
        contenido = [{"type": "text", "text": prompt}]
        for imagen in imagenes:
            datos = base64.b64encode(imagen.read_bytes()).decode()
            contenido.append({"type": "image_url", "image_url": {"url": f"data:image/png;base64,{datos}"}})
    cuerpo: dict[str, Any] = {"model": modelo, "messages": [{"role": "user", "content": contenido}]}
    con_formato = {
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "respuesta", "strict": True, "schema": formato},
        }
    }
    if navegador:
        cuerpo["tools"] = [ABRIR]
    else:
        cuerpo |= con_formato

    gastados = [0, 0]
    correcciones = sin_paginas = 0
    avisado = False
    with open(run_dir / "events.jsonl", "w", encoding="utf-8", newline="\n") as eventos:
        while True:
            try:
                datos = _llamar(config, cuerpo)
            except NoAdmitido:
                # No todos los servicios admiten el formato estricto ni todos los modelos, imágenes.
                if cuerpo.pop("response_format", None):
                    con_formato = {}
                    continue
                if isinstance(cuerpo["messages"][0]["content"], list):
                    print("[aviso] El modelo no admite imágenes: de la plantilla se usa solo su texto.")
                    cuerpo["messages"][0]["content"] = prompt
                    continue
                raise
            eventos.write(json.dumps(datos, ensure_ascii=False) + "\n")
            uso = datos.get("usage") or {}
            gastados[0] += uso.get("prompt_tokens") or 0
            gastados[1] += uso.get("completion_tokens") or 0
            mensaje = datos["choices"][0]["message"]
            # Se devuelve entero: algunos modelos necesitan recibir de nuevo sus campos propios.
            propios = {k: v for k, v in mensaje.items() if v is not None}
            cuerpo["messages"].append({"role": "assistant", "content": ""} | propios)
            texto = _texto(mensaje)

            if navegador and (llamadas := mensaje.get("tool_calls")):
                for linea in _parrafos(texto):
                    print(linea)
                agotado = navegador.abiertas >= MAX_PAGINAS
                for llamada in llamadas:
                    respuesta = _usar_herramienta(llamada, navegador)
                    cuerpo["messages"].append(
                        {"role": "tool", "tool_call_id": llamada.get("id") or "", "content": respuesta}
                    )
                sin_paginas += agotado
                if sin_paginas > 3:
                    raise Fallo("El modelo no terminó tras abrir el máximo de páginas.")
                continue

            if datos["choices"][0].get("finish_reason") == "length":
                raise Fallo("El modelo alcanzó su límite de longitud antes de terminar. Prueba con otro modelo.")
            try:
                salida = extraer(texto)
                fallos = list(errores(salida, formato))
            except ValueError as exc:
                salida, fallos = None, [f"no es un JSON válido: {exc}"]
            if not fallos or correcciones == MAX_CORRECCIONES:
                break
            if navegador and salida is None and not avisado:  # un mensaje intermedio, no la respuesta
                avisado = True
                for linea in _parrafos(texto):
                    print(linea)
                pedido = "Continúa. Si te falta información, usa abrir_pagina; si has terminado, responde solo con el JSON."
            else:
                correcciones += 1
                print("[aviso] La respuesta no tiene el formato esperado; se pide de nuevo")
                pedido = "Responde solo con el objeto JSON completo del esquema. Problemas: " + "; ".join(fallos[:20])
                cuerpo |= con_formato
            cuerpo["messages"].append({"role": "user", "content": pedido})

    print(f"[uso] {gastados[0]} tokens de entrada y {gastados[1]} de salida")
    if fallos:
        print(f"[aviso] {una_linea('; '.join(fallos[:5]))[:500]}")
        return None
    (run_dir / "output.json").write_text(json.dumps(salida, ensure_ascii=False), "utf-8")
    return salida
