#!/usr/bin/env python3
"""Servidor MCP mínimo (stdio) con una única herramienta: `esperar`, una pausa de 10 segundos.

Los agentes no tienen shell ni otra forma de hacer una pausa cuando un portal responde 429.
No recibe parámetros ni accede a archivos ni a la red.
"""

import json
import sys
import time

SEGUNDOS = 10
HERRAMIENTA = {
    "name": "esperar",
    "description": "Espera 10 segundos. Úsala cuando un portal responda 429, antes de continuar.",
    "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    "annotations": {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False},
}


def responder(metodo: str, params: dict) -> dict | None:
    """Resultado de la petición, o None si el método no existe."""
    if metodo == "initialize":
        return {
            "protocolVersion": params.get("protocolVersion", "2025-06-18"),
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "espera", "version": "1.0.0"},
        }
    if metodo == "ping":
        return {}
    if metodo == "tools/list":
        return {"tools": [HERRAMIENTA]}
    if metodo == "tools/call" and params.get("name") == "esperar":
        time.sleep(SEGUNDOS)
        return {"content": [{"type": "text", "text": "Espera terminada. Continúa."}]}
    return None


def main() -> None:
    for linea in sys.stdin.buffer:  # en bytes: JSON es UTF-8, también en Windows
        mensaje = json.loads(linea)
        if "id" not in mensaje or "method" not in mensaje:  # notificaciones: no se responden
            continue
        resultado = responder(mensaje["method"], mensaje.get("params") or {})
        respuesta = {"jsonrpc": "2.0", "id": mensaje["id"]}
        if resultado is None:
            respuesta["error"] = {"code": -32601, "message": "Método no disponible"}
        else:
            respuesta["result"] = resultado
        print(json.dumps(respuesta), flush=True)


if __name__ == "__main__":
    main()
