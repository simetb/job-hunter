"""API de Job Hunter."""

import os
import secrets
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Any
from urllib.parse import unquote

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from pydantic import AfterValidator, BaseModel, Field, StringConstraints
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .archivos import Conflicto
from .models import (
    MAX_PERFIL,
    ConexionApi,
    Empresas,
    EstadoManual,
    Portales,
    PreferenciasGuardadas,
    Preferences,
    Proveedor,
    Respuesta,
    TipoTarea,
    url_copiada,
)
from .store import Store

# Los navegadores llevan cualquier nombre acabado en .localhost a este equipo, sin configurar nada.
ANFITRIONES = ("jobhunter.localhost", "localhost", "127.0.0.1")
MAX_CV_BYTES = 10 * 1024 * 1024

Linea = Annotated[str, StringConstraints(max_length=4000)]


class Eventos(BaseModel):
    id: str
    lineas: list[Linea] = Field(default=[], max_length=500)
    filtrando: bool = False


class Final(BaseModel):
    id: str
    error: Linea | None = None
    resultado: dict[str, Any] | None = None


OfertaId = Annotated[str, Field(pattern=r"^(\d{6,20}|[0-9a-f]{16})$")]


class NuevaCandidatura(BaseModel):
    oferta_id: OfertaId
    cv_id: str | None = None


class SeleccionPortales(BaseModel):
    portales: Portales


class SeleccionProveedor(BaseModel):
    proveedor: Proveedor


class SeleccionEmpresas(BaseModel):
    empresas: Empresas


class Lote(BaseModel):
    candidaturas: list[NuevaCandidatura] = Field(min_length=1, max_length=50)
    crear_cv: bool = False  # uno adaptado a cada oferta, en lugar de los indicados
    aprobar: bool = True  # con `crear_cv`: esperar a que la persona revise cada CV


class NuevaMejora(BaseModel):
    ofertas: list[OfertaId] = Field(min_length=1, max_length=20)
    aplicar: bool = False  # al terminar, además de crear los CV, aplicar con ellos
    aprobar: bool = True  # con `aplicar`: esperar a que la persona revise cada CV


class FinMejora(BaseModel):
    ofertas: list[OfertaId] = Field(max_length=20)  # para las que se crea un CV


class Aprobacion(BaseModel):
    candidaturas: list[NuevaCandidatura] = Field(min_length=1, max_length=200)


class NuevaTarea(BaseModel):
    tipo: TipoTarea
    oferta_id: OfertaId | None = None
    cv_id: str | None = None
    respuestas: list[Respuesta] = Field(default=[], max_length=20)
    # Solo para `evaluacion`: el enlace de la oferta y, si no se puede leer, su texto.
    url: Annotated[str, Field(max_length=2000), AfterValidator(url_copiada)] | None = None
    texto: Annotated[str, StringConstraints(strip_whitespace=True, max_length=40_000)] = ""


class Importacion(BaseModel):
    carpeta: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class Enlace(BaseModel):
    url: Annotated[str, Field(max_length=2000, pattern=r"^https?://[^\s\\\"'<>]+$")]


class Perfil(BaseModel):
    contenido: str = Field(max_length=MAX_PERFIL)


class Progreso(BaseModel):
    estado: EstadoManual


async def leer_pdf(request: Request, x_nombre: str) -> tuple[bytes, str]:
    """El PDF que llega en el cuerpo de la petición y su nombre sin extensión."""
    contenido = bytearray()
    async for parte in request.stream():
        contenido += parte
        if len(contenido) > MAX_CV_BYTES:
            raise HTTPException(413, "El CV supera los 10 MB")
    if not contenido.startswith(b"%PDF-"):
        raise HTTPException(415, "El archivo no es un PDF")
    return bytes(contenido), Path(unquote(x_nombre)).stem.strip()[:120] or "CV"


def create_app(
    data_dir: Path,
    token: str,
    puerto: int = 3000,
    importar: Callable[[Path], object] | None = None,
    abrir_enlace: Callable[[str], object] | None = None,
) -> FastAPI:
    """Lo que solo existe en la versión sin Docker: `importar` copia los datos de otra instalación y
    `abrir_enlace` abre una dirección en el navegador habitual, cuando la web se ve en su propia ventana."""
    if len(token) < 32:
        raise RuntimeError("Falta el token del ejecutor; arranca la aplicación con su orden de inicio")

    origenes = {f"http://{anfitrion}:{puerto}" for anfitrion in ANFITRIONES}

    app = FastAPI(title="Job Hunter", docs_url=None, redoc_url=None, openapi_url=None)
    store = Store(data_dir)

    @app.middleware("http")
    async def solo_origen_local(request: Request, call_next):
        # Impide que otra web abierta en el navegador lance acciones.
        origen = request.headers.get("origin")
        if origen and origen not in origenes:
            return JSONResponse({"detail": "Origen no permitido"}, status_code=403)
        return await call_next(request)

    # Impide ataques de DNS rebinding.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(ANFITRIONES))

    @app.exception_handler(Conflicto)
    async def conflicto(_: Request, exc: Conflicto) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=409)

    def ejecutor(authorization: Annotated[str, Header()] = "") -> None:
        if not secrets.compare_digest(authorization.encode(), f"Bearer {token}".encode()):
            raise HTTPException(401, "Token del ejecutor no válido")

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/installation")
    def instalacion() -> dict[str, bool]:
        return {"importar": importar is not None}

    @app.post("/api/installation/import", status_code=204)
    def importar_datos(datos: Importacion) -> Response:
        if importar is None:
            raise HTTPException(404, "Esta instalación no puede importar datos.")
        store.importar(lambda: importar(Path(datos.carpeta)))
        return Response(status_code=204)

    @app.post("/api/installation/open-link", status_code=204)
    def abrir_en_el_navegador(datos: Enlace) -> Response:
        if abrir_enlace is None:
            raise HTTPException(404, "Esta instalación no puede abrir enlaces.")
        # Sin cifrar, solo los documentos de esta misma aplicación.
        if not datos.url.startswith(("https://", *(f"{origen}/api/" for origen in origenes))):
            raise HTTPException(422, "Dirección no permitida")
        abrir_enlace(datos.url)
        return Response(status_code=204)

    @app.get("/api/preferences")
    def leer_preferencias() -> PreferenciasGuardadas:
        try:
            return store.preferencias()
        except (OSError, ValueError) as exc:
            raise HTTPException(500, f"preferences.json no es válido: {exc}") from exc

    @app.put("/api/preferences")
    def guardar_preferencias(prefs: Preferences) -> Preferences:
        store.guardar_preferencias(prefs)
        return prefs

    @app.put("/api/preferences/portales")
    def guardar_portales(datos: SeleccionPortales) -> PreferenciasGuardadas:
        return store.guardar_portales(datos.portales)

    @app.put("/api/preferences/empresas")
    def guardar_empresas(datos: SeleccionEmpresas) -> PreferenciasGuardadas:
        return store.guardar_empresas(datos.empresas)

    @app.put("/api/preferences/proveedor")
    def guardar_proveedor(datos: SeleccionProveedor) -> PreferenciasGuardadas:
        return store.guardar_proveedor(datos.proveedor)

    @app.get("/api/external-ai")
    def ia_externa() -> dict[str, Any] | None:
        return store.ia_externa()

    @app.put("/api/external-ai")
    def guardar_ia_externa(datos: ConexionApi) -> dict[str, Any] | None:
        store.guardar_ia_externa(datos)
        return store.ia_externa()

    @app.delete("/api/external-ai")
    def quitar_ia_externa() -> None:
        store.quitar_ia_externa()

    @app.get("/api/cvs")
    def cvs() -> list[dict[str, Any]]:
        return store.docs.cvs()

    @app.post("/api/cvs", status_code=201)
    async def subir_cv(
        request: Request, x_nombre: Annotated[str, Header(max_length=900)] = ""
    ) -> list[dict[str, Any]]:
        store.subir_cv(*await leer_pdf(request, x_nombre))
        return store.docs.cvs()

    @app.get("/api/cvs/{cv_id}/pdf")
    def ver_cv(cv_id: str) -> FileResponse:
        return FileResponse(
            store.docs.ruta(cv_id),
            media_type="application/pdf",
            filename=store.docs.cv(cv_id)["archivo"],
            content_disposition_type="inline",
        )

    @app.put("/api/cvs/{cv_id}/principal")
    def hacer_principal(cv_id: str) -> list[dict[str, Any]]:
        store.hacer_principal(cv_id)
        return store.docs.cvs()

    @app.delete("/api/cvs/{cv_id}")
    def quitar_cv(cv_id: str) -> list[dict[str, Any]]:
        store.quitar_cv(cv_id)
        return store.docs.cvs()

    @app.get("/api/template")
    def plantilla() -> dict[str, Any] | None:
        return store.docs.plantilla()

    @app.put("/api/template")
    async def subir_plantilla(
        request: Request, x_nombre: Annotated[str, Header(max_length=900)] = ""
    ) -> dict[str, Any] | None:
        store.docs.guardar_plantilla(*await leer_pdf(request, x_nombre))
        return store.docs.plantilla()

    @app.delete("/api/template")
    def quitar_plantilla() -> None:
        store.docs.quitar_plantilla()

    @app.get("/api/template/pdf")
    def ver_plantilla() -> FileResponse:
        return FileResponse(store.docs.ruta_plantilla(), media_type="application/pdf")

    @app.get("/api/browser")
    def navegador() -> dict[str, Any] | None:
        return store.docs.navegador()

    @app.delete("/api/browser")
    def olvidar_navegador() -> None:
        store.docs.olvidar_navegador()

    @app.get("/api/profile")
    def perfil() -> Perfil:
        return Perfil(contenido=store.docs.perfil())

    @app.put("/api/profile")
    def guardar_perfil(datos: Perfil) -> Perfil:
        store.docs.guardar_perfil(datos.contenido)
        return Perfil(contenido=store.docs.perfil())

    @app.post("/api/profile/interview/save")
    def guardar_entrevista() -> Perfil:
        store.terminar_borrador("entrevista", guardar=True)
        return Perfil(contenido=store.docs.perfil())

    @app.post("/api/profile/draft/save")
    def guardar_borrador() -> Perfil:
        store.terminar_borrador("perfil", guardar=True)
        return Perfil(contenido=store.docs.perfil())

    @app.delete("/api/profile/draft")
    def descartar_borrador() -> list[dict[str, Any]]:
        store.terminar_borrador("perfil", guardar=False)
        return store.tareas()

    @app.delete("/api/profile/interview")
    def descartar_entrevista() -> list[dict[str, Any]]:
        store.terminar_borrador("entrevista", guardar=False)
        return store.tareas()

    @app.get("/api/tasks")
    def tareas() -> list[dict[str, Any]]:
        return store.tareas()

    @app.post("/api/tasks", status_code=202)
    def crear_tarea(datos: NuevaTarea) -> list[dict[str, Any]]:
        store.crear_tarea(**dict(datos))
        return store.tareas()

    @app.delete("/api/evaluations/{oferta_id}")
    def quitar_evaluacion(oferta_id: str) -> list[dict[str, Any]]:
        store.quitar_evaluacion(oferta_id)
        return store.tareas()

    @app.post("/api/improvements", status_code=202)
    def mejorar(datos: NuevaMejora) -> list[dict[str, Any]]:
        store.mejorar(datos.ofertas, datos.aplicar, datos.aprobar)
        return store.tareas()

    @app.post("/api/improvements/save")
    def terminar_mejora(datos: FinMejora) -> dict[str, Any]:
        store.terminar_mejora(datos.ofertas)
        return {"perfil": store.docs.perfil(), "tareas": store.tareas(), "propuestas": store.candidaturas()}

    @app.delete("/api/improvements")
    def descartar_mejora() -> list[dict[str, Any]]:
        store.descartar_mejora()
        return store.tareas()

    @app.get("/api/results")
    def resultados() -> dict[str, Any]:
        return store.resultados()

    @app.get("/api/search")
    def estado() -> dict[str, Any]:
        return store.estado()

    @app.post("/api/search", status_code=202)
    def buscar() -> dict[str, Any]:
        try:
            store.iniciar()
        except (OSError, ValueError) as exc:
            raise HTTPException(500, f"preferences.json no es válido: {exc}") from exc
        return store.estado()

    @app.get("/api/applications")
    def candidaturas() -> list[dict[str, Any]]:
        return store.candidaturas()

    @app.post("/api/applications", status_code=202)
    def preparar(datos: NuevaCandidatura) -> list[dict[str, Any]]:
        store.preparar([(datos.oferta_id, datos.cv_id)])
        return store.candidaturas()

    @app.post("/api/applications/batch", status_code=202)
    def preparar_varias(datos: Lote) -> list[dict[str, Any]]:
        pares = [(c.oferta_id, c.cv_id) for c in datos.candidaturas]
        store.preparar(pares, datos.crear_cv, datos.aprobar)
        return store.candidaturas()

    @app.post("/api/applications/approve", status_code=202)
    def aprobar_cv(datos: Aprobacion) -> list[dict[str, Any]]:
        store.aprobar_cv([(c.oferta_id, c.cv_id) for c in datos.candidaturas])
        return store.candidaturas()

    @app.delete("/api/applications/{oferta_id}")
    def quitar_de_la_cola(oferta_id: str) -> list[dict[str, Any]]:
        store.quitar_de_la_cola(oferta_id)
        return store.candidaturas()

    @app.patch("/api/applications/{oferta_id}")
    def cambiar_estado(oferta_id: str, datos: Progreso) -> list[dict[str, Any]]:
        store.cambiar_estado(oferta_id, datos.estado)
        return store.candidaturas()

    @app.post("/api/runner/claim", dependencies=[Depends(ejecutor)])
    def reclamar() -> dict[str, Any]:
        return {"trabajo": store.reclamar()}

    @app.post("/api/runner/events", dependencies=[Depends(ejecutor)], status_code=204)
    def eventos(datos: Eventos) -> Response:
        store.registrar(datos.id, datos.lineas, datos.filtrando)
        return Response(status_code=204)

    @app.post("/api/runner/finish", dependencies=[Depends(ejecutor)], status_code=204)
    def finalizar(datos: Final) -> Response:
        store.finalizar(datos.id, datos.error, datos.resultado)
        return Response(status_code=204)

    return app


def desde_entorno() -> FastAPI:
    """Factoría que usa uvicorn (`--factory`)."""
    token_file = Path(os.environ.get("RUNNER_TOKEN_FILE", "/run/secrets/runner_token"))
    return create_app(Path(os.environ.get("DATA_DIR", "/data")), token_file.read_text("utf-8").strip())
