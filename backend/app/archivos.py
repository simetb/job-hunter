"""Utilidades comunes de persistencia."""

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class Conflicto(Exception):
    """La operación no es posible en el estado actual."""


def ahora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def escribir(path: Path, contenido: bytes) -> None:
    """Escritura atómica: nunca deja un archivo a medias."""
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(contenido)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def escribir_json(path: Path, datos: Any) -> None:
    escribir(path, (json.dumps(datos, ensure_ascii=False, indent=2) + "\n").encode())
