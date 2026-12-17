"""La web compilada, cuando la sirve este mismo proceso. En la versión con Docker lo hace nginx."""

import mimetypes
from pathlib import Path

from fastapi import FastAPI, Request
from starlette.staticfiles import StaticFiles

# Las mismas que en frontend/nginx.conf.
CABECERAS = {
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}
# En Windows los tipos salen del registro del sistema, que otros programas pueden haber cambiado.
TIPOS = {".js": "text/javascript", ".css": "text/css", ".html": "text/html", ".svg": "image/svg+xml", ".woff2": "font/woff2"}


def servir_web(app: FastAPI, carpeta: Path) -> None:
    for extension, tipo in TIPOS.items():
        mimetypes.add_type(tipo, extension)

    @app.middleware("http")
    async def cabeceras(request: Request, call_next):
        respuesta = await call_next(request)
        for nombre, valor in CABECERAS.items():
            respuesta.headers.setdefault(nombre, valor)
        if respuesta.headers.get("content-type", "").startswith("text/html"):
            respuesta.headers["Cache-Control"] = "no-cache"  # tras actualizar, carga la versión nueva
        return respuesta

    app.mount("/", StaticFiles(directory=carpeta, html=True))
