"""Copia los datos de otra instalación de Job Hunter, por ejemplo la que usa Docker."""

import json
import shutil
import tempfile
import time
from pathlib import Path

from arranque import ErrorDeArranque

JSON = ("preferences.json", "results.json", "run.json", "applications.json", "tasks.json", "cvs.json", "plantilla.json")
OTROS = ("profile.md", "profile.anterior.md", "plantilla.pdf")
# Si existe alguno, en el destino ya hay trabajo de la persona.
PROPIOS = ("profile.md", "cvs.json", "applications.json", "results.json", "plantilla.pdf")
ACTIVOS = {
    "run.json": ("pendiente", "buscando", "filtrando"),
    "tasks.json": ("pendiente", "en_curso"),
    "applications.json": ("creando_cv", "pendiente", "preparando"),
}


def _origen(carpeta: Path) -> Path:
    """Admite la carpeta del programa o directamente la de sus datos."""
    for candidata in (carpeta / "data", carpeta):
        if any((candidata / nombre).is_file() for nombre in ("preferences.json", "profile.md", "cvs.json")):
            return candidata
    raise ErrorDeArranque(f"No hay datos de Job Hunter en {carpeta}")


def _comprobar(origen: Path) -> None:
    for nombre in JSON:
        ruta = origen / nombre
        if not ruta.is_file():
            continue
        try:
            datos = json.loads(ruta.read_bytes())
        except ValueError as exc:
            raise ErrorDeArranque(f"{ruta} está dañado. No se ha importado nada.") from exc
        elementos = datos if isinstance(datos, list) else [datos]
        if any(isinstance(e, dict) and e.get("estado") in ACTIVOS.get(nombre, ()) for e in elementos):
            raise ErrorDeArranque("La otra instalación tiene trabajos en marcha. Espera a que terminen o cancélalos.")


def importar(carpeta: Path, destino: Path, sustituir: bool = False) -> tuple[int, Path | None]:
    """Devuelve cuántos archivos se han copiado y dónde quedan los datos que había, si los había."""
    origen = _origen(carpeta.expanduser().resolve())
    if destino.resolve() == origen:
        raise ErrorDeArranque("Esa carpeta es la que ya utiliza esta instalación.")
    _comprobar(origen)
    if not sustituir and any((destino / nombre).exists() for nombre in PROPIOS):
        raise ErrorDeArranque(
            "Esta instalación ya tiene datos. Desde un terminal se pueden reemplazar, con copia de los actuales: "
            "programa.py importar CARPETA --sustituir"
        )

    destino.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    # Se completa aparte: si algo falla, los datos actuales no cambian.
    nueva = Path(tempfile.mkdtemp(dir=destino.parent, prefix=".importando-"))
    try:
        archivos = [origen / nombre for nombre in (*JSON, *OTROS) if (origen / nombre).is_file()]
        archivos += sorted((origen / "cvs").glob("*.pdf"))
        for archivo in archivos:
            copia = nueva / archivo.relative_to(origen)
            copia.parent.mkdir(mode=0o700, exist_ok=True)
            shutil.copyfile(archivo, copia)
            copia.chmod(0o600)
        # La conexión con la IA externa puede haberse configurado justo antes de importar.
        for carpeta_datos in (destino, origen):
            if (conexion := carpeta_datos / "ia-externa.json").is_file():
                shutil.copyfile(conexion, nueva / conexion.name)
                (nueva / conexion.name).chmod(0o600)
                break
        anterior = None
        if destino.exists():
            anterior = destino.with_name(f"{destino.name}.anterior-{time.strftime('%Y%m%d-%H%M%S')}")
            destino.rename(anterior)
        nueva.rename(destino)
    except BaseException:
        shutil.rmtree(nueva, ignore_errors=True)
        raise
    return len(archivos), anterior
