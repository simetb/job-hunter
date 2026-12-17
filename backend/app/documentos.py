"""CV (PDF) y perfil profesional (Markdown) del usuario."""

import json
import uuid
from pathlib import Path
from typing import Any

from .archivos import Conflicto, ahora, escribir, escribir_json

MAX_CVS = 200  # al aplicar en lote se puede crear uno por oferta


class Documentos:
    """El bloqueo lo aporta `Store`, que es quien llama a los métodos que escriben."""

    def __init__(self, data_dir: Path) -> None:
        self._dir = data_dir / "cvs"
        self._indice = data_dir / "cvs.json"
        self._perfil = data_dir / "profile.md"
        self._plantilla = data_dir / "plantilla.pdf"
        self._datos_plantilla = data_dir / "plantilla.json"
        self._navegador = data_dir / "navegador.json"

    # --- CV ----------------------------------------------------------------

    def cvs(self) -> list[dict[str, Any]]:
        return json.loads(self._indice.read_bytes()) if self._indice.exists() else []

    def cv(self, cv_id: str | None = None) -> dict[str, Any]:
        """El CV indicado o, si no se indica, el principal."""
        cvs = self.cvs()
        if not cvs:
            raise Conflicto("Sube primero un CV.")
        for cv in cvs:
            if cv["id"] == cv_id or (cv_id is None and cv["principal"]):
                return cv
        raise Conflicto("Ese CV ya no existe.")

    def ruta(self, cv_id: str) -> Path:
        return self._dir / f"{self.cv(cv_id)['id']}.pdf"

    def anadir(self, contenido: bytes, nombre: str, archivo: str, **datos: Any) -> dict[str, Any]:
        """`archivo` es el nombre con el que se adjunta en una candidatura."""
        cvs = self.cvs()
        if len(cvs) >= MAX_CVS:
            raise Conflicto(f"Ya hay {MAX_CVS} CV. Quita alguno antes de añadir otro.")
        cv = {
            "id": uuid.uuid4().hex,
            "nombre": nombre,
            "archivo": archivo,
            "principal": not cvs,
            "creado": ahora(),
            "generado": False,
            "oferta": None,
            "avisos": [],
        } | datos
        self._dir.mkdir(mode=0o700, exist_ok=True)
        escribir(self._dir / f"{cv['id']}.pdf", contenido)
        escribir_json(self._indice, [cv, *cvs])
        return cv

    def hacer_principal(self, cv_id: str) -> None:
        elegido = self.cv(cv_id)["id"]
        escribir_json(self._indice, [c | {"principal": c["id"] == elegido} for c in self.cvs()])

    def quitar(self, cv_id: str) -> None:
        cv, ruta = self.cv(cv_id), self.ruta(cv_id)
        resto = [c for c in self.cvs() if c["id"] != cv_id]
        if cv["principal"] and resto:
            siguiente = next((c for c in resto if not c["generado"]), resto[0])
            siguiente["principal"] = True
        escribir_json(self._indice, resto)
        ruta.unlink(missing_ok=True)

    # --- Plantilla: CV de referencia para el aspecto de los que crea la IA -------

    def plantilla(self) -> dict[str, Any] | None:
        if not self._plantilla.exists() or not self._datos_plantilla.exists():
            return None
        return json.loads(self._datos_plantilla.read_bytes())

    def ruta_plantilla(self) -> Path:
        if not self.plantilla():
            raise Conflicto("No hay ninguna plantilla.")
        return self._plantilla

    def guardar_plantilla(self, contenido: bytes, nombre: str) -> None:
        escribir(self._plantilla, contenido)
        escribir_json(self._datos_plantilla, {"nombre": nombre, "creada": ahora()})

    def quitar_plantilla(self) -> None:
        self._datos_plantilla.unlink(missing_ok=True)
        self._plantilla.unlink(missing_ok=True)

    # --- Chrome elegido para aplicar, si había varios conectados. Lo escribe el ejecutor ---

    def navegador(self) -> dict[str, Any] | None:
        return json.loads(self._navegador.read_bytes()) if self._navegador.exists() else None

    def olvidar_navegador(self) -> None:
        self._navegador.unlink(missing_ok=True)

    # --- Perfil --------------------------------------------------------------

    def perfil(self) -> str:
        return self._perfil.read_text("utf-8") if self._perfil.exists() else ""

    def sustituir_perfil(self, contenido: str) -> None:
        """Guarda un perfil redactado por la IA y conserva una copia del anterior."""
        if anterior := self.perfil():
            escribir(self._perfil.with_name("profile.anterior.md"), anterior.encode())
        self.guardar_perfil(contenido)

    def guardar_perfil(self, contenido: str) -> None:
        if contenido.strip():
            escribir(self._perfil, contenido.encode())
        else:
            self._perfil.unlink(missing_ok=True)
