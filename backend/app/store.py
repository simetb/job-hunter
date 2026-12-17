"""Estado de la aplicación en archivos JSON y ciclo de vida de los trabajos."""

import json
import threading
import time
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal

from pydantic import ValidationError

from .archivos import Conflicto, ahora, escribir_json
from .cv_pdf import crear_pdf
from .documentos import Documentos
from .models import (
    PREFERENCIAS_INICIALES,
    Analisis,
    ChromeConectado,
    ConexionApi,
    ConexionProbada,
    CvGenerado,
    Diagnostico,
    Entrevista,
    Empresa,
    Escaneo,
    EscaneoEmpresas,
    EstadoManual,
    Evaluacion,
    MejoraDePerfil,
    Oferta,
    PerfilDeCv,
    Portal,
    PreferenciasGuardadas,
    Preparacion,
    Proveedor,
    Respuesta,
    Revision,
    TipoTarea,
    YaAplicadas,
    clave_de_oferta,
    validar_ofertas,
)

ACTIVOS = ("pendiente", "buscando", "filtrando")
EN_COLA = ("creando_cv", "por_aprobar", "pendiente")  # Claude aún no ha abierto la oferta
EN_PREPARACION = (*EN_COLA, "preparando")
EN_TAREA = ("pendiente", "en_curso")
MAX_LOGS = 1000
RUNNER_CONECTADO_S = 10
RUNNER_PERDIDO_S = 60
BUENA_OFERTA = 80  # compatibilidad a partir de la cual se compara sola al terminar la búsqueda
MAX_COMPARACIONES = 3


class Store:
    def __init__(self, data_dir: Path) -> None:
        self.preferences_path = data_dir / "preferences.json"
        self.results_path = data_dir / "results.json"
        self.run_path = data_dir / "run.json"
        self.applications_path = data_dir / "applications.json"
        self.tasks_path = data_dir / "tasks.json"
        self.ia_externa_path = data_dir / "ia-externa.json"
        self.docs = Documentos(data_dir)
        self._lock = threading.RLock()
        self._runner_visto: float | None = None
        self._inicio = time.monotonic()
        if not self.preferences_path.exists():  # primera vez
            self.guardar_preferencias(PREFERENCIAS_INICIALES)

    # --- Preferencias y resultados -------------------------------------

    def preferencias(self) -> PreferenciasGuardadas:
        return PreferenciasGuardadas.model_validate_json(self.preferences_path.read_bytes())

    def _preferencias_completas(self) -> PreferenciasGuardadas:
        prefs = self.preferencias()
        if not prefs.puestos or not prefs.ubicaciones:
            raise Conflicto("Indica al menos un puesto y una ubicación en la configuración de la búsqueda.")
        return prefs

    def guardar_preferencias(self, prefs: PreferenciasGuardadas) -> None:
        with self._lock:
            escribir_json(self.preferences_path, prefs.model_dump())

    def guardar_portales(self, portales: list[Portal]) -> PreferenciasGuardadas:
        with self._lock:
            prefs = self.preferencias().model_copy(update={"portales": portales})
            self.guardar_preferencias(prefs)
            return prefs

    def guardar_empresas(self, empresas: list[Empresa]) -> PreferenciasGuardadas:
        with self._lock:
            prefs = self.preferencias().model_copy(update={"empresas": empresas})
            self.guardar_preferencias(prefs)
            return prefs

    def guardar_proveedor(self, proveedor: Proveedor) -> PreferenciasGuardadas:
        with self._lock:
            prefs = self.preferencias().model_copy(update={"proveedor_ia": proveedor})
            self.guardar_preferencias(prefs)
            return prefs

    def ia_externa(self) -> dict[str, Any] | None:
        """La conexión guardada, sin la clave: solo la lee el ejecutor."""
        datos = self._leer_ia_externa()
        if datos is None:
            return None
        return {"direccion": datos["direccion"], "modelo": datos["modelo"], "con_clave": bool(datos["clave"])}

    def _leer_ia_externa(self) -> dict[str, Any] | None:
        return json.loads(self.ia_externa_path.read_bytes()) if self.ia_externa_path.exists() else None

    def guardar_ia_externa(self, conexion: ConexionApi) -> None:
        with self._lock:
            datos = conexion.model_dump()
            if datos["clave"] is None:
                anterior = self._leer_ia_externa()
                # La clave de un servicio nunca se envía a otro.
                mismo = anterior and anterior["direccion"] == datos["direccion"]
                datos["clave"] = anterior["clave"] if anterior and mismo else ""
            escribir_json(self.ia_externa_path, datos)  # solo la puede leer el usuario
            self._olvidar_conexion()

    def quitar_ia_externa(self) -> None:
        with self._lock:
            self.ia_externa_path.unlink(missing_ok=True)
            self._olvidar_conexion()

    def _olvidar_conexion(self) -> None:
        """La comprobación anterior ya no vale."""
        tareas = self.tareas()
        vigentes = [t for t in tareas if t["tipo"] != "conexion"]
        if len(vigentes) < len(tareas):
            escribir_json(self.tasks_path, vigentes)

    def _ya_aplicadas(self) -> YaAplicadas:
        return YaAplicadas([c["oferta"] for c in self.candidaturas()])

    def resultados(self) -> dict[str, Any]:
        """Ofertas de la última búsqueda, sin las que ya tienen propuesta."""
        datos = self._leer_resultados()
        aplicadas = self._ya_aplicadas()
        nuevas = [o for o in datos["ofertas"] if o not in aplicadas]
        return datos | {"ofertas": nuevas, "aplicadas": len(datos["ofertas"]) - len(nuevas)}

    def _leer_resultados(self) -> dict[str, Any]:
        if not self.results_path.exists():
            return {"ofertas": [], "descartes": [], "error": None}
        try:
            ofertas, descartes = validar_ofertas(json.loads(self.results_path.read_bytes()))
        except ValueError as exc:
            return {"ofertas": [], "descartes": [], "error": f"results.json no es válido: {exc}"}
        return {"ofertas": ofertas, "descartes": descartes, "error": None}

    def _oferta(self, oferta_id: str) -> Oferta:
        """Una oferta de los resultados, evaluada por su enlace o con propuesta."""
        for oferta in self._leer_resultados()["ofertas"]:
            if oferta.clave == oferta_id:
                return oferta
        for tarea in self.tareas():
            if tarea["tipo"] == "evaluacion" and tarea["oferta_id"] == oferta_id and tarea["resultado"]:
                return Oferta.model_validate(tarea["resultado"]["oferta"])
            if tarea["tipo"] == "mejora":  # puede durar más que los resultados de la búsqueda
                for elegida in tarea["ofertas"]:
                    if elegida["oferta_id"] == oferta_id:
                        return Oferta.model_validate(elegida["oferta"])
        if candidatura := self._buscar(self.candidaturas(), oferta_id):
            return Oferta.model_validate(candidatura["oferta"])
        raise Conflicto("La oferta ya no está disponible.")

    def importar(self, copiar: Callable[[], Any]) -> None:
        """Sustituye los datos por los de otra instalación. Espera a que no haya nada en marcha."""
        with self._lock:
            run = self._leer_run()
            ocupado = (run and run["estado"] in ACTIVOS) or any(t["estado"] in EN_TAREA for t in self.tareas())
            if ocupado or any(c["estado"] in EN_PREPARACION for c in self.candidaturas()):
                raise Conflicto("Hay trabajos en marcha. Espera a que terminen para importar los datos.")
            copiar()

    # --- Búsqueda --------------------------------------------------------

    def _leer_run(self) -> dict[str, Any] | None:
        return json.loads(self.run_path.read_bytes()) if self.run_path.exists() else None

    def _cerrar(self, run: dict[str, Any], error: str | None) -> None:
        run["estado"] = "error" if error else "completado"
        run["error"] = error
        run["fin"] = ahora()

    def _segundos_sin_runner(self) -> float:
        return time.monotonic() - (self._runner_visto or self._inicio)

    def estado(self) -> dict[str, Any]:
        with self._lock:
            run = self._leer_run()
            sin_runner = self._segundos_sin_runner()
            if run and run["estado"] in ("buscando", "filtrando") and sin_runner > RUNNER_PERDIDO_S:
                self._cerrar(run, "El ejecutor local dejó de responder durante la búsqueda.")
                escribir_json(self.run_path, run)
            if sin_runner > RUNNER_PERDIDO_S:
                self._abandonar("El ejecutor local dejó de responder.")
            if run:
                run.pop("preferencias")
            conectado = self._runner_visto is not None and sin_runner < RUNNER_CONECTADO_S
            return {"busqueda": run, "ejecutor_conectado": conectado}

    def iniciar(self) -> None:
        with self._lock:
            run = self._leer_run()
            if run and run["estado"] in ACTIVOS:
                raise Conflicto("Ya hay una búsqueda en curso.")
            prefs = self._preferencias_completas()
            escribir_json(
                self.run_path,
                {
                    "id": uuid.uuid4().hex,
                    "proveedor": prefs.proveedor_ia,
                    "modelo": prefs.modelo("busqueda"),
                    "estado": "pendiente",
                    "creada": ahora(),
                    "fin": None,
                    "error": None,
                    "total": None,
                    "logs": [],
                    "preferencias": prefs.model_dump(),
                },
            )

    # --- Operaciones del ejecutor local ------------------------------------

    def reclamar(self) -> dict[str, str] | None:
        """Entrega el siguiente trabajo: búsqueda, candidaturas y tareas, en ese orden."""
        with self._lock:
            self._runner_visto = time.monotonic()
            # Hay un único ejecutor: si pide trabajo, abandonó el anterior.
            self._abandonar("El ejecutor local se reinició.")
            run = self._leer_run()
            if run and run["estado"] in ("buscando", "filtrando"):
                self._cerrar(run, "El ejecutor local se reinició durante la búsqueda.")
                escribir_json(self.run_path, run)
            elif run and run["estado"] == "pendiente":
                run["estado"] = "buscando"
                escribir_json(self.run_path, run)
                return {
                    "tipo": "busqueda",
                    "id": run["id"],
                    "proveedor": run["proveedor"],
                    "modelo": run.get("modelo", ""),
                }

            candidaturas = self.candidaturas()
            pendientes = [c for c in candidaturas if c["estado"] == "pendiente"]
            if pendientes:
                siguiente = min(pendientes, key=lambda c: c["actualizada"])
                self._pasar_a(siguiente, "preparando")
                escribir_json(self.applications_path, candidaturas)
                return {
                    "tipo": "candidatura",
                    "id": siguiente["id"],
                    "modelo": siguiente.get("modelo", ""),
                }

            tareas = self.tareas()
            tarea = next((t for t in tareas if t["estado"] == "pendiente"), None)
            if tarea is None:
                return None
            tarea["estado"] = "en_curso"
            escribir_json(self.tasks_path, tareas)
            return {
                "tipo": "tarea",
                "id": tarea["id"],
                "proveedor": tarea["proveedor"],
                "modelo": tarea.get("modelo", ""),
            }

    def _run_activo(self, run_id: str) -> dict[str, Any]:
        self._runner_visto = time.monotonic()
        run = self._leer_run()
        if not run or run["id"] != run_id or run["estado"] not in ("buscando", "filtrando"):
            raise Conflicto("La búsqueda ya no está activa.")
        return run

    def registrar(self, run_id: str, lineas: list[str], filtrando: bool) -> None:
        with self._lock:
            if candidaturas := self._en_preparacion(run_id):
                if lineas:
                    actual = self._buscar(candidaturas, run_id)
                    actual["logs"] = (actual["logs"] + lineas)[-MAX_LOGS:]
                    escribir_json(self.applications_path, candidaturas)
                return
            if tareas := self._en_curso(run_id):
                if lineas:
                    tarea = self._buscar(tareas, run_id)
                    tarea["logs"] = (tarea["logs"] + lineas)[-MAX_LOGS:]
                    escribir_json(self.tasks_path, tareas)
                return
            run = self._run_activo(run_id)
            if not lineas and not filtrando:
                return  # solo latido
            run["logs"] = (run["logs"] + lineas)[-MAX_LOGS:]
            if filtrando:
                run["estado"] = "filtrando"
            escribir_json(self.run_path, run)

    def finalizar(self, run_id: str, error: str | None, resultado: Any = None) -> None:
        with self._lock:
            if candidaturas := self._en_preparacion(run_id):
                self._finalizar_candidatura(self._buscar(candidaturas, run_id), error, resultado)
                escribir_json(self.applications_path, candidaturas)
                return
            if tareas := self._en_curso(run_id):
                tarea = self._buscar(tareas, run_id)
                self._finalizar_tarea(tarea, error, resultado)
                self._separar_analisis(tareas, tarea)
                escribir_json(self.tasks_path, tareas)
                self._cv_terminado(tarea)
                return
            run = self._run_activo(run_id)
            if error is None:
                error = self._validar_resultados(run)
            self._cerrar(run, error)
            escribir_json(self.run_path, run)
            if error is None and run["preferencias"].get("comparar_automaticamente", True):
                self._comparar_buenas_ofertas()

    def _validar_resultados(self, run: dict[str, Any]) -> str | None:
        """Filtra results.json con las preferencias con las que se lanzó la búsqueda."""
        try:
            datos = json.loads(self.results_path.read_bytes())
            ofertas, descartes = validar_ofertas(
                datos, PreferenciasGuardadas.model_validate(run["preferencias"]), self._ya_aplicadas()
            )
        except (OSError, ValueError) as exc:
            return f"La IA no generó un results.json válido: {exc}"
        escribir_json(self.results_path, [o.model_dump(mode="json") for o in ofertas])
        run["logs"] += [f"[validación] Descartada {d}" for d in descartes]
        run["logs"].append(f"[validación] {len(ofertas)} de {len(datos)} ofertas aceptadas")
        run["logs"] = run["logs"][-MAX_LOGS:]
        run["total"] = len(ofertas)
        return None

    # --- Candidaturas ------------------------------------------------------

    def candidaturas(self) -> list[dict[str, Any]]:
        with self._lock:
            if not self.applications_path.exists():
                return []
            return json.loads(self.applications_path.read_bytes())

    @staticmethod
    def _buscar(candidaturas: list[dict[str, Any]], id_: str) -> dict[str, Any] | None:
        return next((c for c in candidaturas if c["id"] == id_), None)

    @staticmethod
    def _pasar_a(candidatura: dict[str, Any], estado: str) -> None:
        candidatura["estado"] = estado
        candidatura["actualizada"] = ahora()
        candidatura["historial"].append({"estado": estado, "fecha": candidatura["actualizada"]})

    def _cv_elegido(self, candidatura: dict[str, Any], aprobar: bool = False) -> None:
        """Siguiente paso cuando la candidatura ya tiene CV."""
        if aprobar:
            self._pasar_a(candidatura, "por_aprobar")
        elif candidatura["oferta"].get("tipo") == "publicacion":
            # No hay formulario que rellenar: se postula por el medio que indica la publicación.
            candidatura["pendientes"] = [
                candidatura["oferta"].get("como_aplicar")
                or "Consulta en la publicación cómo presentar tu candidatura."
            ]
            self._pasar_a(candidatura, "lista")
        else:
            self._pasar_a(candidatura, "pendiente")

    def _en_preparacion(self, id_: str) -> list[dict[str, Any]] | None:
        """Todas las candidaturas, si `id_` es la que se está preparando."""
        candidaturas = self.candidaturas()
        actual = self._buscar(candidaturas, id_)
        if not actual or actual["estado"] != "preparando":
            return None
        self._runner_visto = time.monotonic()
        return candidaturas

    def _finalizar_candidatura(
        self, actual: dict[str, Any], error: str | None, resultado: Any
    ) -> None:
        if error is None:
            try:
                preparacion = Preparacion.model_validate(resultado)
            except ValidationError:
                error = "Claude no informó del resultado."
            else:
                actual["resumen"] = preparacion.resumen
                actual["pendientes"] = preparacion.pendientes
                self._pasar_a(actual, preparacion.estado)
                return
        actual["error"] = error
        self._pasar_a(actual, "error")

    def _abandonar(self, motivo: str) -> None:
        """Marca como fallido el trabajo que el ejecutor dejó a medias (salvo la búsqueda)."""
        tareas = self.tareas()
        a_medias = [t for t in tareas if t["estado"] == "en_curso"]
        for tarea in a_medias:
            tarea.update(estado="error", error=motivo, fin=ahora())
        if a_medias:
            escribir_json(self.tasks_path, tareas)
            for tarea in a_medias:
                self._cv_terminado(tarea)

        candidaturas = self.candidaturas()
        abandonadas = [c for c in candidaturas if c["estado"] == "preparando"]
        for candidatura in abandonadas:
            candidatura["error"] = motivo
            self._pasar_a(candidatura, "error")
        if abandonadas:
            escribir_json(self.applications_path, candidaturas)

    def preparar(
        self,
        solicitudes: list[tuple[str, str | None]],
        crear_cv: bool = False,
        aprobar: bool = True,
        rehacer: bool = False,
    ) -> None:
        """Encola candidaturas, nuevas o repetidas, como pares (oferta, CV). O todas o ninguna.

        Sin CV usa el de la preparación anterior o, si es la primera, el de por defecto.
        Con `crear_cv` usa uno adaptado a cada oferta, que se crea si no existe o si se pide
        `rehacer`, y con `aprobar` espera a que la persona lo revise.
        """
        with self._lock:
            if crear_cv and not self.docs.perfil():
                raise Conflicto("Para crear un CV por oferta, completa antes tu perfil profesional.")
            candidaturas = self.candidaturas()
            modelo = self.preferencias().modelos.claude.propuesta
            por_crear: list[str] = []
            # Del revés porque cada una se inserta al principio: quedan en el orden pedido.
            for oferta_id, cv_id in reversed(solicitudes):
                actual = self._buscar(candidaturas, oferta_id)
                if crear_cv:
                    cv = next((c for c in self.docs.cvs() if c["oferta"] == oferta_id and not rehacer), None)
                else:
                    if actual and cv_id is None and actual["cv"]:
                        cv_id = actual["cv"]["id"]
                    cv = self.docs.cv(cv_id)
                if actual is None:
                    actual = {
                        "id": oferta_id,
                        "oferta": self._oferta(oferta_id).model_dump(mode="json"),
                        "historial": [],
                    }
                    candidaturas.insert(0, actual)
                elif actual["estado"] not in ("lista", "requiere_accion", "error"):
                    raise Conflicto(
                        f"La candidatura «{actual['oferta']['puesto']}» ya está en marcha o enviada."
                    )
                actual["cv"] = cv and {"id": cv["id"], "nombre": cv["nombre"]}
                actual["modelo"] = modelo
                actual["aprobar"] = crear_cv and aprobar
                actual.update(error=None, resumen="", pendientes=[], logs=[])
                if cv is None:
                    por_crear.append(oferta_id)
                    self._pasar_a(actual, "creando_cv")
                else:
                    self._cv_elegido(actual, actual["aprobar"])

            for oferta_id in reversed(por_crear):
                tarea = self._tarea_de_cv(self.tareas(), oferta_id)
                if not tarea or tarea["estado"] not in EN_TAREA:
                    self.crear_tarea("cv", oferta_id)
            escribir_json(self.applications_path, candidaturas)

    @staticmethod
    def _tarea_de_cv(tareas: list[dict[str, Any]], oferta_id: str) -> dict[str, Any] | None:
        return next((t for t in tareas if t["tipo"] == "cv" and t["oferta_id"] == oferta_id), None)

    def _cv_terminado(self, tarea: dict[str, Any]) -> None:
        """Continúa la candidatura que esperaba el CV que creaba `tarea`."""
        if tarea["tipo"] != "cv" or not tarea["oferta_id"]:
            return
        candidaturas = self.candidaturas()
        actual = self._buscar(candidaturas, tarea["oferta_id"])
        if not actual or actual["estado"] != "creando_cv":
            return
        if tarea["estado"] == "completada":
            cv = self.docs.cv(tarea["resultado"]["cv_id"])
            actual["cv"] = {"id": cv["id"], "nombre": cv["nombre"]}
            self._cv_elegido(actual, actual["aprobar"])
        else:
            actual["error"] = f"No se pudo crear el CV: {tarea['error']}"
            self._pasar_a(actual, "error")
        escribir_json(self.applications_path, candidaturas)

    def aprobar_cv(self, aprobadas: list[tuple[str, str | None]]) -> None:
        """La persona da por bueno el CV, o elige otro, y la candidatura pasa a la cola."""
        with self._lock:
            candidaturas = self.candidaturas()
            for oferta_id, cv_id in aprobadas:
                actual = self._buscar(candidaturas, oferta_id)
                if actual is None or actual["estado"] != "por_aprobar":
                    raise Conflicto("Esa candidatura ya no está pendiente de aprobación.")
                cv = self.docs.cv(cv_id or actual["cv"]["id"])
                actual["cv"] = {"id": cv["id"], "nombre": cv["nombre"]}
                self._cv_elegido(actual)
            escribir_json(self.applications_path, candidaturas)

    def quitar_de_la_cola(self, oferta_id: str) -> None:
        """Cancela una candidatura que Claude aún no ha empezado."""
        with self._lock:
            candidaturas = self.candidaturas()
            actual = self._buscar(candidaturas, oferta_id)
            if actual is None or actual["estado"] not in EN_COLA:
                raise Conflicto("Esa candidatura ya no está en cola.")
            if actual["estado"] == "creando_cv":
                tareas = self.tareas()
                tarea = self._tarea_de_cv(tareas, oferta_id)
                # Si la IA ya lo está creando, termina y el CV queda guardado.
                if tarea and tarea["estado"] == "pendiente":
                    tareas.remove(tarea)
                    escribir_json(self.tasks_path, tareas)
            historial = actual["historial"]
            while historial and historial[-1]["estado"] in EN_COLA:
                historial.pop()
            if historial:  # se estaba repitiendo: vuelve a como estaba
                actual.update(estado=historial[-1]["estado"], actualizada=historial[-1]["fecha"])
            else:
                candidaturas.remove(actual)
            escribir_json(self.applications_path, candidaturas)

    def cambiar_estado(self, oferta_id: str, estado: EstadoManual) -> None:
        """Registra el progreso que indica la persona."""
        with self._lock:
            candidaturas = self.candidaturas()
            actual = self._buscar(candidaturas, oferta_id)
            if actual is None:
                raise Conflicto("Esa candidatura no existe.")
            if actual["estado"] in EN_PREPARACION:
                raise Conflicto("Esta candidatura todavía se está preparando.")
            if actual["estado"] != estado:
                actual["error"] = None
                self._pasar_a(actual, estado)
                escribir_json(self.applications_path, candidaturas)

    # --- Tareas de IA: análisis de ofertas, revisión y generación de CV --------

    def tareas(self) -> list[dict[str, Any]]:
        with self._lock:
            return json.loads(self.tasks_path.read_bytes()) if self.tasks_path.exists() else []

    def _en_curso(self, id_: str) -> list[dict[str, Any]] | None:
        """Todas las tareas, si `id_` es la que se está ejecutando."""
        tareas = self.tareas()
        actual = self._buscar(tareas, id_)
        if not actual or actual["estado"] != "en_curso":
            return None
        self._runner_visto = time.monotonic()
        return tareas

    def crear_tarea(
        self,
        tipo: TipoTarea,
        oferta_id: str | None = None,
        cv_id: str | None = None,
        respuestas: list[Respuesta] | None = None,
        url: str | None = None,
        texto: str = "",
        mejora: dict[str, Any] | None = None,
    ) -> None:
        """Encola una tarea. Repetirla conserva el resultado anterior hasta tener el nuevo.

        Cada ronda de la entrevista o de la mejora repite la tarea con `respuestas` nuevas, que
        se acumulan. `mejora` son los datos con los que empieza la segunda.
        """
        with self._lock:
            if tipo in ("revision", "perfil"):
                oferta_id, cv_id = None, self.docs.cv(cv_id)["id"]
            else:
                cv_id = None
            if tipo in ("entrevista", "mejora", "portales", "empresas", "diagnostico", "chrome", "conexion"):
                oferta_id = None
            if tipo == "evaluacion":
                if url is None:
                    raise Conflicto("Indica el enlace de la oferta que quieres evaluar.")
                oferta_id = clave_de_oferta(url)
            if tipo == "cv" and not self.docs.perfil():
                raise Conflicto("Añade primero tu perfil profesional.")
            if tipo in ("analisis", "evaluacion"):
                if oferta_id is None:
                    raise Conflicto("Indica la oferta que quieres analizar.")
                if not self.docs.cvs() and not self.docs.perfil():
                    raise Conflicto("Sube primero un CV o tu perfil profesional.")

            tareas = self.tareas()
            if tipo == "perfil":  # solo hay un borrador: el último
                if any(t["tipo"] == "perfil" and t["estado"] in EN_TAREA for t in tareas):
                    raise Conflicto("Ya se está creando un perfil a partir de un CV.")
                tareas = [t for t in tareas if t["tipo"] != "perfil"]
            clave = {"tipo": tipo, "oferta_id": oferta_id, "cv_id": cv_id}
            tarea = next((t for t in tareas if clave.items() <= t.items()), None)
            if tarea and tarea["estado"] in EN_TAREA:
                raise Conflicto("Esa tarea ya está en marcha.")
            if tipo == "entrevista" and not (
                tarea or respuestas or self.docs.cvs() or self.docs.perfil()
            ):
                raise Conflicto("Responde a las primeras preguntas para empezar.")
            if tipo == "mejora" and not (tarea or mejora):
                raise Conflicto("No hay ninguna mejora de compatibilidad en curso.")
            if tarea:
                tareas.remove(tarea)
            else:
                tarea = {"id": uuid.uuid4().hex, **clave, "oferta": None, "resultado": None, **(mejora or {})}
                if oferta_id and tipo != "evaluacion":
                    tarea["oferta"] = self._oferta(oferta_id).model_dump(mode="json")
            if tipo in ("entrevista", "mejora"):
                nuevas = [r.model_dump() for r in respuestas or []]
                tarea["respuestas"] = tarea.get("respuestas", []) + nuevas
            if tipo == "evaluacion":
                tarea.update(oferta={"url": url}, texto=texto)
            recomendar = tipo in ("portales", "empresas")
            prefs = self._preferencias_completas() if recomendar else self.preferencias()
            if recomendar:  # para saber si la búsqueda ha cambiado desde el escaneo
                tarea["busca"] = {"puestos": prefs.puestos, "ubicaciones": prefs.ubicaciones}
            usos = {
                "analisis": "analisis",
                "evaluacion": "analisis",
                "portales": "busqueda",
                "empresas": "busqueda",
            }
            tarea.update(
                proveedor=prefs.proveedor_ia,
                modelo=prefs.modelo(usos.get(tipo, "cv")),
                estado="pendiente",
                creada=ahora(),
                fin=None,
                error=None,
                logs=[],
            )
            if tipo == "chrome":  # solo lo controla Claude
                tarea.update(proveedor="claude", modelo=prefs.modelos.claude.busqueda)
            if tipo == "conexion":
                tarea.update(proveedor="api", modelo="")
            escribir_json(self.tasks_path, [*tareas, tarea])  # la cola va por orden de llegada

    def quitar_evaluacion(self, oferta_id: str) -> None:
        with self._lock:
            tareas = self.tareas()
            evaluacion = next(
                (t for t in tareas if t["tipo"] == "evaluacion" and t["oferta_id"] == oferta_id), None
            )
            if evaluacion is None:
                raise Conflicto("Esa evaluación ya no existe.")
            if evaluacion["estado"] == "en_curso":
                raise Conflicto("Espera a que la IA termine la evaluación.")
            tareas.remove(evaluacion)
            escribir_json(self.tasks_path, tareas)

    @staticmethod
    def _separar_analisis(tareas: list[dict[str, Any]], tarea: dict[str, Any]) -> None:
        """Guarda el análisis de una evaluación como el de cualquier otra oferta."""
        if tarea["tipo"] != "evaluacion" or tarea["estado"] != "completada":
            return
        analisis = tarea["resultado"].pop("analisis")
        anterior = next(
            (t for t in tareas if t["tipo"] == "analisis" and t["oferta_id"] == tarea["oferta_id"]), None
        )
        if anterior and anterior["estado"] in EN_TAREA:
            return  # se está repitiendo: valdrá el nuevo
        if anterior:
            tareas.remove(anterior)
        tareas.append(
            {k: v for k, v in tarea.items() if k != "texto"}
            | {
                "id": uuid.uuid4().hex,
                "tipo": "analisis",
                "oferta": tarea["resultado"]["oferta"],
                "resultado": analisis,
                "logs": [],
            }
        )

    def terminar_borrador(self, tipo: Literal["entrevista", "perfil"], guardar: bool) -> None:
        """Cierra la entrevista o la lectura de un CV y, si se pide, guarda su borrador como perfil."""
        with self._lock:
            tareas = self.tareas()
            tarea = next((t for t in tareas if t["tipo"] == tipo), None)
            if tarea is None:
                raise Conflicto("No hay ningún borrador de perfil en marcha.")
            if tarea["estado"] in EN_TAREA:
                raise Conflicto("Espera a que la IA termine el borrador.")
            if guardar:
                if not tarea["resultado"]:
                    raise Conflicto("Todavía no hay un borrador que guardar.")
                self.docs.sustituir_perfil(tarea["resultado"]["perfil"])
            tareas.remove(tarea)
            escribir_json(self.tasks_path, tareas)

    # --- Mejora de la compatibilidad con una o varias ofertas --------------------

    def _mejora(self) -> dict[str, Any] | None:
        return next((t for t in self.tareas() if t["tipo"] == "mejora"), None)

    def mejorar(self, ofertas: list[str], aplicar: bool, aprobar: bool) -> None:
        """Encola la primera ronda y, antes, el análisis de las ofertas que aún no lo tengan."""
        with self._lock:
            if not self.docs.perfil():
                raise Conflicto("Para mejorar la compatibilidad, completa antes tu perfil profesional.")
            if self._mejora():
                raise Conflicto("Ya hay una mejora de compatibilidad en curso. Termínala o descártala.")
            elegidas = [
                {"oferta_id": id_, "oferta": self._oferta(id_).model_dump(mode="json"), "inicial": None}
                for id_ in dict.fromkeys(ofertas)
            ]
            con_analisis = {
                t["oferta_id"]
                for t in self.tareas()
                if t["tipo"] == "analisis" and (t["resultado"] or t["estado"] in EN_TAREA)
            }
            for elegida in elegidas:
                if elegida["oferta_id"] not in con_analisis:
                    self.crear_tarea("analisis", elegida["oferta_id"])
            datos = {"ofertas": elegidas, "aplicar": aplicar, "aprobar": aprobar}
            self.crear_tarea("mejora", mejora=datos)

    def _aceptar_mejora(self, tarea: dict[str, Any], mejora: MejoraDePerfil) -> dict[str, Any]:
        """Ordena las ofertas como se pidieron y añade la compatibilidad de la que partía cada una."""
        valoradas = {o.oferta_id: o for o in mejora.ofertas}
        previas = {
            t["oferta_id"]: t["resultado"]["compatibilidad_perfil"]
            for t in self.tareas()
            if t["tipo"] == "analisis" and t["resultado"]
        }
        ofertas = []
        for elegida in tarea["ofertas"]:
            valorada = valoradas.get(elegida["oferta_id"])
            if valorada is None:
                raise Conflicto("La IA no ha valorado todas las ofertas. Vuelve a intentarlo.")
            if elegida["inicial"] is None:
                previa = previas.get(elegida["oferta_id"])
                elegida["inicial"] = valorada.compatibilidad if previa is None else previa
            ofertas.append(valorada.model_dump() | {"inicial": elegida["inicial"]})
        return mejora.model_dump() | {"ofertas": ofertas}

    def terminar_mejora(self, ofertas: list[str]) -> None:
        """Guarda el borrador como perfil y crea un CV nuevo para cada una de `ofertas`."""
        with self._lock:
            mejora = self._mejora()
            if mejora is None:
                raise Conflicto("No hay ninguna mejora de compatibilidad en curso.")
            if mejora["estado"] in EN_TAREA:
                raise Conflicto("Espera a que la IA termine esta ronda.")
            if not mejora["resultado"]:
                raise Conflicto("Todavía no hay un borrador que guardar.")
            ofertas = list(dict.fromkeys(ofertas))
            if not set(ofertas) <= {o["oferta_id"] for o in mejora["ofertas"]}:
                raise Conflicto("Una de las ofertas no forma parte de esta mejora.")
            # Se comprueba antes de guardar nada: un CV a medias usaría el perfil anterior.
            if any(
                t["tipo"] == "cv" and t["oferta_id"] in ofertas and t["estado"] in EN_TAREA
                for t in self.tareas()
            ):
                raise Conflicto("Ya se está creando un CV para una de las ofertas. Espera a que termine.")
            if ofertas and mejora["aplicar"]:
                self.preparar([(o, None) for o in ofertas], True, mejora["aprobar"], rehacer=True)
            else:
                for oferta_id in ofertas:
                    self.crear_tarea("cv", oferta_id)
            self.docs.sustituir_perfil(mejora["resultado"]["perfil"])
            escribir_json(self.tasks_path, [t for t in self.tareas() if t["tipo"] != "mejora"])

    def descartar_mejora(self) -> None:
        with self._lock:
            mejora = self._mejora()
            if mejora is None:
                raise Conflicto("No hay ninguna mejora de compatibilidad en curso.")
            if mejora["estado"] == "en_curso":
                raise Conflicto("Espera a que la IA termine esta ronda.")
            escribir_json(self.tasks_path, [t for t in self.tareas() if t["tipo"] != "mejora"])

    def _comparar_buenas_ofertas(self) -> None:
        if not self.docs.cvs() and not self.docs.perfil():
            return
        analizadas = {t["oferta_id"] for t in self.tareas() if t["tipo"] == "analisis"}
        buenas = [o for o in self.resultados()["ofertas"] if o.compatibilidad >= BUENA_OFERTA]
        for oferta in buenas[:MAX_COMPARACIONES]:
            if oferta.clave not in analizadas:
                self.crear_tarea("analisis", oferta.clave)

    def _finalizar_tarea(self, tarea: dict[str, Any], error: str | None, resultado: Any) -> None:
        tarea["fin"] = ahora()
        if error is None:
            try:
                tarea["resultado"] = self._aceptar_resultado(tarea, resultado)
                tarea.update(estado="completada", error=None)
                return
            except ValidationError as exc:
                detalle = exc.errors()[0]
                campo = ".".join(str(p) for p in detalle["loc"])
                error = f"La IA devolvió un resultado no válido: {campo}: {detalle['msg']}"
            except Conflicto as exc:
                error = str(exc)
        tarea.update(estado="error", error=error)

    def _aceptar_resultado(self, tarea: dict[str, Any], resultado: Any) -> dict[str, Any]:
        if tarea["tipo"] == "revision":
            return Revision.model_validate(resultado).model_dump()

        if tarea["tipo"] == "diagnostico":
            return Diagnostico.model_validate(resultado).model_dump()

        if tarea["tipo"] == "conexion":
            return ConexionProbada.model_validate(resultado).model_dump()

        if tarea["tipo"] == "chrome":
            return ChromeConectado.model_validate(resultado).model_dump()

        if tarea["tipo"] == "portales":
            return Escaneo.model_validate(resultado).model_dump() | {"busca": tarea["busca"]}

        if tarea["tipo"] == "empresas":
            return EscaneoEmpresas.model_validate(resultado).model_dump() | {"busca": tarea["busca"]}

        if tarea["tipo"] == "evaluacion":
            evaluacion = Evaluacion.model_validate(resultado)
            return {
                "oferta": evaluacion.como_oferta(tarea["oferta"]["url"]).model_dump(mode="json"),
                "activa": evaluacion.oferta.activa,
                "analisis": self._con_nombres(evaluacion.analisis),
            }

        if tarea["tipo"] == "perfil":
            return PerfilDeCv.model_validate(resultado).model_dump()

        if tarea["tipo"] == "mejora":
            return self._aceptar_mejora(tarea, MejoraDePerfil.model_validate(resultado))

        if tarea["tipo"] == "entrevista":
            return Entrevista.model_validate(resultado).model_dump()

        if tarea["tipo"] == "analisis":
            return self._con_nombres(Analisis.model_validate(resultado))

        generado = CvGenerado.model_validate(resultado)
        oferta = tarea["oferta"]
        cv = self.docs.anadir(
            crear_pdf(generado),
            nombre=f"{oferta['puesto']} ({oferta['empresa']})" if oferta else "CV general",
            archivo=f"CV {generado.nombre}.pdf",  # lo ve la empresa: sin mencionar otras ofertas
            generado=True,
            oferta=tarea["oferta_id"],
            avisos=generado.avisos,
        )
        return {"cv_id": cv["id"]}

    def _con_nombres(self, analisis: Analisis) -> dict[str, Any]:
        """Añade el nombre de cada CV, porque puede quitarse después, y los ordena."""
        nombres = {c["id"]: c["nombre"] for c in self.docs.cvs()}
        datos = analisis.model_dump()
        datos["cvs"] = sorted(
            (c | {"nombre": nombres[c["cv_id"]]} for c in datos["cvs"] if c["cv_id"] in nombres),
            key=lambda c: c["compatibilidad"],
            reverse=True,
        )
        return datos

    def subir_cv(self, contenido: bytes, nombre: str) -> None:
        with self._lock:
            self.docs.anadir(contenido, nombre, archivo=f"{nombre}.pdf")

    def hacer_principal(self, cv_id: str) -> None:
        with self._lock:
            self.docs.hacer_principal(cv_id)

    def quitar_cv(self, cv_id: str) -> None:
        with self._lock:
            tareas = self.tareas()
            if any(t["cv_id"] == cv_id and t["estado"] in EN_TAREA for t in tareas):
                raise Conflicto("Ese CV se está revisando. Espera a que termine.")
            if any(
                c["cv"] and c["cv"]["id"] == cv_id and c["estado"] in EN_PREPARACION
                for c in self.candidaturas()
            ):
                raise Conflicto("Ese CV se está usando en una propuesta. Espera a que termine.")
            self.docs.quitar(cv_id)
            escribir_json(self.tasks_path, [t for t in tareas if t["cv_id"] != cv_id])
