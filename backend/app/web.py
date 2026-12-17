"""The compiled web app, when this same process serves it. With Docker, nginx does it."""

import mimetypes
from pathlib import Path

from fastapi import FastAPI, Request
from starlette.staticfiles import StaticFiles

# Same as in frontend/nginx.conf.
HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}
# On Windows the types come from the system registry, which other programs may have changed.
TYPES = {".js": "text/javascript", ".css": "text/css", ".html": "text/html", ".svg": "image/svg+xml", ".woff2": "font/woff2"}


def serve_web(app: FastAPI, folder: Path) -> None:
    for extension, content_type in TYPES.items():
        mimetypes.add_type(content_type, extension)

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        for name, value in HEADERS.items():
            response.headers.setdefault(name, value)
        if response.headers.get("content-type", "").startswith("text/html"):
            response.headers["Cache-Control"] = "no-cache"  # after an update, load the new version
        return response

    app.mount("/", StaticFiles(directory=folder, html=True))
