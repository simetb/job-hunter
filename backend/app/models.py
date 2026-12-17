"""Modelos de datos y reglas de validación de las ofertas."""

import hashlib
import re
import unicodedata
from datetime import date, datetime, timedelta, timezone
from typing import Annotated, Any, Literal, get_args
from urllib.parse import parse_qsl, unquote, urlencode, urlsplit

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationError,
    computed_field,
    field_validator,
    model_validator,
)

Proveedor = Literal["claude", "codex", "api"]  # api: una IA externa
Modalidad = Literal["remoto", "hibrido", "presencial"]
Nivel = Literal["practicas", "junior", "mid-level", "senior", "lead"]
Texto = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
TextoLargo = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]
ListaTexto = Annotated[list[Texto], Field(max_length=50)]

URL_LINKEDIN = re.compile(r"^/jobs/view/(?:[^/]*-)?(\d{6,})/?$")
# Publicación del muro de una empresa o persona, en sus dos formatos de enlace.
URL_PUBLICACION = re.compile(
    r"^/posts/[^/]*-(?:activity|ugcPost|share)-(\d{18,20})(?:-[\w-]*)?/?$"
    r"|^/feed/update/urn:li:(?:activity|ugcPost|share):(\d{18,20})/?$"
)
SEGUIMIENTO = re.compile(r"(utm_|trk|gclid|fbclid|mc_)", re.IGNORECASE)


# Solo nombres de dominio públicos: sin IP, puertos ni rutas. Acaba en los permisos de la CLI.
DOMINIO = re.compile(r"(?=.{4,100}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}")
DOMINIOS_LOCALES = (".localhost", ".local", ".internal", ".test", ".lan")


def normalizar_dominio(valor: Any) -> Any:
    """Acepta también una dirección completa: «https://www.infojobs.net/ofertas» es «infojobs.net»."""
    if not isinstance(valor, str):
        return valor
    host = re.sub(r"^[a-z]+://", "", valor.strip().lower()).split("/")[0].removeprefix("www.")
    if not DOMINIO.fullmatch(host) or host.endswith(DOMINIOS_LOCALES):
        raise ValueError("no es una dirección web válida, como infojobs.net")
    return host


Dominio = Annotated[str, BeforeValidator(normalizar_dominio)]


class Portal(BaseModel):
    """Web de empleo en la que se busca, con sus subdominios."""

    model_config = ConfigDict(extra="forbid")

    nombre: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
    dominio: Dominio

    def contiene(self, host: str) -> bool:
        return host == self.dominio or host.endswith(f".{self.dominio}")


LINKEDIN = Portal(nombre="LinkedIn", dominio="linkedin.com")


def id_de_publicacion(url: str) -> int | None:
    """Número de una publicación de LinkedIn, o None si la URL es de otra cosa."""
    partes = urlsplit(url)
    if not LINKEDIN.contiene(partes.hostname or ""):
        return None
    encontrado = URL_PUBLICACION.match(unquote(partes.path))
    return int(encontrado.group(1) or encontrado.group(2)) if encontrado else None


def sin_repetir(portales: list[Portal]) -> list[Portal]:
    if len({p.dominio for p in portales}) < len(portales):
        raise ValueError("hay un portal repetido")
    return portales


Portales = Annotated[list[Portal], Field(min_length=1, max_length=10), AfterValidator(sin_repetir)]


class Empresa(BaseModel):
    """Empresa de interés. `web` es su página de empleo, en la que también se buscan ofertas."""

    model_config = ConfigDict(extra="forbid")

    nombre: Texto
    web: Dominio | None = None

    @model_validator(mode="before")
    @classmethod
    def solo_el_nombre(cls, valor: Any) -> Any:
        return {"nombre": valor} if isinstance(valor, str) else valor

    def contiene(self, host: str) -> bool:
        return self.web is not None and (host == self.web or host.endswith(f".{self.web}"))


def empresas_sin_repetir(empresas: list[Empresa]) -> list[Empresa]:
    if len({e.nombre.casefold() for e in empresas}) < len(empresas):
        raise ValueError("hay una empresa repetida")
    return empresas


Empresas = Annotated[list[Empresa], Field(max_length=30), AfterValidator(empresas_sin_repetir)]


# Se pasa a la CLI como argumento: no puede empezar por guion. Vacío: el predeterminado de la CLI.
Modelo = Annotated[str, StringConstraints(pattern=r"^([A-Za-z0-9][A-Za-z0-9._\[\]-]{0,79})?$")]


# Los servicios externos usan nombres como «proveedor/modelo:variante». Vacío: el de la conexión.
ModeloApi = Annotated[str, StringConstraints(pattern=r"^([A-Za-z0-9@][A-Za-z0-9._:/@\[\]-]{0,119})?$")]


class ModelosClaude(BaseModel):
    """Modelo para cada uso. Los valores por defecto son los recomendados."""

    model_config = ConfigDict(extra="forbid")

    busqueda: Modelo = "claude-sonnet-5-5"
    analisis: Modelo = "claude-opus-5-5"
    cv: Modelo = "claude-opus-5-5"
    propuesta: Modelo = "claude-opus-5-5"


class ModelosCodex(BaseModel):
    model_config = ConfigDict(extra="forbid")

    busqueda: Modelo = "gpt-6.2-sol"
    analisis: Modelo = "gpt-6.3-astra"
    cv: Modelo = "gpt-6.3-astra"


class ModelosApi(BaseModel):
    model_config = ConfigDict(extra="forbid")

    busqueda: ModeloApi = ""
    analisis: ModeloApi = ""
    cv: ModeloApi = ""


class Modelos(BaseModel):
    model_config = ConfigDict(extra="forbid")

    claude: ModelosClaude = ModelosClaude()
    codex: ModelosCodex = ModelosCodex()
    api: ModelosApi = ModelosApi()


TipoBusqueda = Literal["ofertas", "publicaciones"]


class PreferenciasGuardadas(BaseModel):
    """Lo que hay en preferences.json. Recién instalada la aplicación, aún sin puestos ni ubicaciones."""

    model_config = ConfigDict(extra="forbid")

    # ofertas: las de los portales. publicaciones: las del muro de empresas y reclutadores en LinkedIn.
    tipos_busqueda: list[TipoBusqueda] = Field(default=["ofertas"], min_length=1)
    portales: Portales = [LINKEDIN]
    # Tienen prioridad en la búsqueda, pero no la limitan.
    empresas: Empresas = []
    puestos: ListaTexto
    salario_minimo: int = Field(ge=0, le=100_000_000_000)  # hay monedas con importes muy altos (CLP, COP…)
    moneda: str = Field(pattern=r"^[A-Z]{3}$")
    aceptar_salario_no_publicado: bool
    ubicaciones: ListaTexto
    modalidades: list[Modalidad] = Field(min_length=1)
    # Habilidades, herramientas o sectores de cualquier profesión, no solo tecnologías.
    tecnologias_preferidas: ListaTexto
    tecnologias_excluidas: ListaTexto
    # Condición en lenguaje natural que interpreta el agente de búsqueda.
    filtro_personalizado: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] = ""
    nivel_experiencia: list[Nivel] = Field(min_length=1)
    antiguedad_maxima_dias: int = Field(ge=1, le=90)
    compatibilidad_minima: int = Field(ge=0, le=100)
    maximo_resultados: int = Field(ge=1, le=50)
    proveedor_ia: Proveedor
    comparar_automaticamente: bool = True
    modelos: Modelos = Modelos()

    def modelo(self, uso: Literal["busqueda", "analisis", "cv"]) -> str:
        return getattr(getattr(self.modelos, self.proveedor_ia), uso)


class Preferences(PreferenciasGuardadas):
    """Las que guarda la persona: con todo lo necesario para buscar."""

    puestos: Annotated[ListaTexto, Field(min_length=1)]
    ubicaciones: Annotated[ListaTexto, Field(min_length=1)]


PREFERENCIAS_INICIALES = PreferenciasGuardadas(
    puestos=[],
    salario_minimo=0,
    moneda="EUR",
    aceptar_salario_no_publicado=True,
    ubicaciones=[],
    modalidades=["remoto", "hibrido", "presencial"],
    tecnologias_preferidas=[],
    tecnologias_excluidas=[],
    nivel_experiencia=["junior", "mid-level", "senior"],
    antiguedad_maxima_dias=30,
    compatibilidad_minima=60,
    maximo_resultados=20,
    proveedor_ia="claude",
)


def url_de_oferta(value: str) -> str:
    """Comprueba que la URL es de una oferta o publicación concreta y le quita el seguimiento."""
    value = value.strip()
    parts = urlsplit(value)
    host = parts.hostname or ""
    if parts.scheme != "https" or not DOMINIO.fullmatch(host) or host.endswith(DOMINIOS_LOCALES):
        raise ValueError("no es una URL https válida")
    if LINKEDIN.contiene(host):
        if not URL_LINKEDIN.match(parts.path) and not id_de_publicacion(value):
            raise ValueError("no apunta a una oferta (/jobs/view/…) ni a una publicación (/posts/…)")
        return f"https://{host}{parts.path}"
    # En otros portales la consulta puede identificar la oferta: solo se quita el seguimiento.
    consulta = urlencode([(k, v) for k, v in parse_qsl(parts.query) if not SEGUIMIENTO.match(k)])
    if parts.path in ("", "/") and not consulta:
        raise ValueError("no apunta a una oferta concreta")
    return f"https://{host}{parts.path}" + (f"?{consulta}" if consulta else "")


def url_copiada(value: str) -> str:
    """Como `url_de_oferta`, para un enlace copiado del navegador."""
    value = value.strip()
    if not re.match(r"[a-z]+://", value, re.IGNORECASE):
        value = f"https://{value}"
    parts = urlsplit(re.sub(r"^http://", "https://", value, flags=re.IGNORECASE))
    # En los listados de LinkedIn, la oferta abierta va en la consulta.
    actual = dict(parse_qsl(parts.query)).get("currentJobId", "")
    if LINKEDIN.contiene(parts.hostname or "") and re.fullmatch(r"\d{6,20}", actual):
        return f"https://www.linkedin.com/jobs/view/{actual}/"
    return url_de_oferta(parts.geturl())


def clave_de_oferta(url: str) -> str:
    partes = urlsplit(url)
    if numero := id_de_publicacion(url):
        return str(numero)
    if LINKEDIN.contiene(partes.hostname or ""):
        return URL_LINKEDIN.match(partes.path).group(1)  # type: ignore[union-attr]
    sin_www = url.removeprefix("https://").removeprefix("www.").rstrip("/")
    return hashlib.sha256(sin_www.encode()).hexdigest()[:16]


class Oferta(BaseModel):
    id: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    puesto: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
    empresa: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
    ubicacion: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)]
    modalidad: Modalidad | None  # None: la oferta no la indica
    salario_minimo: float | None = Field(ge=0)
    salario_maximo: float | None = Field(ge=0)
    fecha_publicacion: date | None
    tecnologias: list[Texto]
    compatibilidad: int = Field(ge=0, le=100)
    motivo_compatibilidad: TextoLargo
    requisitos_faltantes: list[TextoLargo]
    url: str
    estado: Literal["nueva"]
    # Solo en publicaciones: el medio que indican para postular.
    como_aplicar: TextoLargo = ""
    portal: str = ""  # nombre visible; lo pone el backend

    @field_validator("url")
    @classmethod
    def url_de_una_oferta(cls, value: str) -> str:
        return url_de_oferta(value)

    @field_validator("fecha_publicacion")
    @classmethod
    def fecha_no_futura(cls, value: date | None) -> date | None:
        if value and value > date.today() + timedelta(days=1):  # margen por zona horaria
            raise ValueError("la fecha de publicación es futura")
        return value

    @model_validator(mode="after")
    def fecha_de_la_publicacion(self) -> "Oferta":
        """LinkedIn incluye el momento de publicación en el número: es más fiable que la IA."""
        if numero := id_de_publicacion(self.url):
            self.fecha_publicacion = datetime.fromtimestamp((numero >> 22) / 1000, timezone.utc).date()
            if self.fecha_publicacion > date.today() + timedelta(days=1):
                raise ValueError("el identificador de la publicación no es válido")
        return self

    @model_validator(mode="after")
    def rango_salarial(self) -> "Oferta":
        if (
            self.salario_minimo is not None
            and self.salario_maximo is not None
            and self.salario_minimo > self.salario_maximo
        ):
            raise ValueError("el salario mínimo supera al máximo")
        return self

    @property
    def host(self) -> str:
        return urlsplit(self.url).hostname or ""

    @computed_field
    @property
    def tipo(self) -> Literal["oferta", "publicacion"]:
        return "publicacion" if id_de_publicacion(self.url) else "oferta"

    @computed_field
    @property
    def clave(self) -> str:
        """Identifica la oferta en la aplicación: su número en LinkedIn o un resumen de la URL."""
        return clave_de_oferta(self.url)

    @model_validator(mode="after")
    def nombre_del_portal(self) -> "Oferta":
        if not self.portal:
            self.portal = LINKEDIN.nombre if LINKEDIN.contiene(self.host) else self.host.removeprefix("www.")
        return self


EstadoManual = Literal["enviada", "entrevista", "oferta", "rechazada"]


# Los textos de la IA se recortan en lugar de rechazar todo el resultado.
TextoIA = Annotated[str, BeforeValidator(lambda v: v.strip()[:2000] if isinstance(v, str) else v)]
TextoIAObligatorio = Annotated[TextoIA, Field(min_length=1)]
Porcentaje = Annotated[int, Field(ge=0, le=100)]


class Preparacion(BaseModel):
    """Lo que informa el agente al terminar de preparar una candidatura."""

    estado: Literal["lista", "requiere_accion"]
    resumen: TextoIA
    pendientes: list[TextoIA]


TipoTarea = Literal["analisis", "revision", "cv", "entrevista", "perfil", "mejora", "portales", "empresas", "evaluacion", "diagnostico", "chrome", "conexion"]
MAX_PERFIL = 200_000


class Respuesta(BaseModel):
    """Vacía si la persona prefirió no contestar."""

    pregunta: str = Field(min_length=1, max_length=2000)
    respuesta: str = Field(max_length=5000)


class Pregunta(BaseModel):
    pregunta: TextoIAObligatorio
    ayuda: TextoIA


class Entrevista(BaseModel):
    """Borrador del perfil y siguientes preguntas. Sin preguntas, está completo."""

    perfil: str = Field(min_length=1, max_length=MAX_PERFIL)
    preguntas: list[Pregunta]


class PerfilDeCv(BaseModel):
    """Perfil redactado a partir de un CV, a la espera de que la persona lo revise."""

    perfil: str = Field(min_length=1, max_length=MAX_PERFIL)
    avisos: list[TextoIA]


class RequisitoPendiente(BaseModel):
    requisito: TextoIAObligatorio
    motivo: TextoIA


class OfertaMejorada(BaseModel):
    """Compatibilidad de una oferta con el borrador del perfil y lo que sigue sin cubrir."""

    oferta_id: str
    compatibilidad: Porcentaje
    motivo: TextoIA
    pendientes: list[RequisitoPendiente]


class MejoraDePerfil(BaseModel):
    """Borrador del perfil completado para unas ofertas. Sin preguntas, no se puede mejorar más."""

    perfil: str = Field(min_length=1, max_length=MAX_PERFIL)
    cambios: list[TextoIA]
    preguntas: list[Pregunta]
    ofertas: list[OfertaMejorada]


class PortalRecomendado(BaseModel):
    nombre: Annotated[TextoIA, Field(min_length=1, max_length=60)]
    dominio: Dominio
    pais: TextoIA
    especializado: bool
    motivo: TextoIA
    # Si la IA pudo leer sus ofertas sin iniciar sesión.
    acceso: Literal["abierto", "limitado", "sin_comprobar"]


class Agente(BaseModel):
    version: str | None  # nula si no está instalado
    sesion: bool
    problema: str | None


class Diagnostico(BaseModel):
    """Lo que hay instalado en el equipo. Lo comprueba el ejecutor, sin IA."""

    sistema: Literal["linux", "windows", "macos"]
    agentes: dict[Literal["claude", "codex"], Agente]


def direccion_de_api(valor: str) -> str:
    """Dirección base de la API. Sin cifrar, solo en este equipo: viajan la clave y el perfil."""
    valor = valor.strip().rstrip("/").removesuffix("/chat/completions").rstrip("/")
    try:
        partes = urlsplit(valor)
        _ = partes.port
    except ValueError as exc:
        raise ValueError("no es una dirección válida") from exc
    if not partes.hostname or partes.username or partes.query or partes.fragment or re.search(r"\s", valor):
        raise ValueError("no es una dirección válida, como https://api.openai.com/v1")
    local = partes.hostname in ("localhost", "127.0.0.1", "::1")
    if partes.scheme != "https" and not (partes.scheme == "http" and local):
        raise ValueError("debe empezar por https://, salvo si el modelo está en este equipo")
    return valor


class ConexionApi(BaseModel):
    """IA externa con una API compatible con la de OpenAI."""

    model_config = ConfigDict(extra="forbid")

    direccion: Annotated[str, Field(max_length=300), AfterValidator(direccion_de_api)]
    modelo: Annotated[ModeloApi, Field(min_length=1)]
    # Nula: conservar la guardada. Solo caracteres que admite una cabecera.
    clave: Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[!-~]{0,500}$")] | None = None


class ConexionProbada(BaseModel):
    modelo: str
    herramientas: bool  # sin ellas no puede consultar la web


class ChromeConectado(BaseModel):
    nombre: Texto


class Escaneo(BaseModel):
    """Portales de empleo recomendados para los puestos y países de la búsqueda."""

    resumen: TextoIA
    portales: list[PortalRecomendado]

    @field_validator("portales", mode="before")
    @classmethod
    def solo_validos(cls, valor: Any) -> Any:
        """Un dominio mal escrito no invalida el resto de recomendaciones."""
        if not isinstance(valor, list):
            return valor
        validos: dict[str, PortalRecomendado] = {}
        for item in valor:
            try:
                portal = PortalRecomendado.model_validate(item)
            except ValidationError:
                continue
            validos.setdefault(portal.dominio, portal)
        return list(validos.values())[:15]


class EmpresaRecomendada(BaseModel):
    nombre: Annotated[TextoIA, Field(min_length=1, max_length=100)]
    sector: TextoIA
    pais: TextoIA
    web: Dominio | None
    motivo: TextoIA
    vacantes_confirmadas: bool

    @field_validator("web", mode="wrap")
    @classmethod
    def web_opcional(cls, valor: Any, validar: Any) -> str | None:
        """Una web mal escrita no invalida la recomendación."""
        try:
            web = validar(valor) if valor else None
        except ValueError:
            return None
        return None if web and LINKEDIN.contiene(web) else web


class EscaneoEmpresas(BaseModel):
    """Empresas recomendadas para los puestos y países de la búsqueda."""

    resumen: TextoIA
    empresas: list[EmpresaRecomendada]

    @field_validator("empresas")
    @classmethod
    def sin_repetidas(cls, empresas: list[EmpresaRecomendada]) -> list[EmpresaRecomendada]:
        return list({e.nombre.casefold(): e for e in reversed(empresas)}.values())[::-1][:20]


class CvComparado(BaseModel):
    cv_id: str
    compatibilidad: Porcentaje
    motivo: TextoIA


class Requisito(BaseModel):
    requisito: TextoIAObligatorio
    obligatorio: bool
    # en_perfil: la experiencia consta en el perfil, pero ningún CV la menciona.
    estado: Literal["cumple", "en_perfil", "parcial", "falta"]
    detalle: TextoIA
    impacto: Literal["alto", "medio", "bajo"]
    mejora: TextoIA


class Analisis(BaseModel):
    """Comparación de una oferta con los CV y el perfil."""

    oferta_completa: bool
    resumen: TextoIA
    cvs: list[CvComparado]
    compatibilidad_perfil: Porcentaje | None
    requisitos: list[Requisito]


def fecha_o_nada(valor: Any) -> date | None:
    """Una fecha mal escrita o futura no invalida la evaluación."""
    try:
        fecha = date.fromisoformat(str(valor))
    except ValueError:
        return None
    return fecha if fecha <= date.today() else None


class DatosOferta(BaseModel):
    """Lo que la IA lee de una oferta cuyo enlace indica la persona."""

    puesto: TextoIAObligatorio
    empresa: TextoIA
    ubicacion: TextoIA
    modalidad: Modalidad | None
    salario_minimo: float | None
    salario_maximo: float | None
    fecha_publicacion: Annotated[date | None, BeforeValidator(fecha_o_nada)]
    tecnologias: list[TextoIA]
    como_aplicar: TextoIA
    activa: bool | None  # None: no se ha podido saber


class Evaluacion(BaseModel):
    oferta: DatosOferta
    analisis: Analisis

    def como_oferta(self, url: str) -> Oferta:
        """La oferta evaluada, con el mismo formato que las de la búsqueda."""
        datos = self.oferta.model_dump(exclude={"activa"})
        analisis = self.analisis
        compatibilidad = analisis.compatibilidad_perfil
        if compatibilidad is None:
            compatibilidad = max((c.compatibilidad for c in analisis.cvs), default=0)
        return Oferta.model_validate(
            datos
            | {
                "id": f"evaluacion-{clave_de_oferta(url)}",
                "puesto": datos["puesto"][:300],
                "empresa": datos["empresa"][:300] or "Empresa no indicada",
                "ubicacion": datos["ubicacion"][:300],
                "tecnologias": [t[:100] for t in datos["tecnologias"] if t][:10],
                "compatibilidad": compatibilidad,
                "motivo_compatibilidad": "",
                "requisitos_faltantes": [],
                "url": url,
                "estado": "nueva",
            }
        )


class Omision(BaseModel):
    experiencia: TextoIAObligatorio
    sugerencia: TextoIA


class Mejora(BaseModel):
    problema: TextoIAObligatorio
    propuesta: TextoIA


class Revision(BaseModel):
    """Qué parte de la experiencia expresa un CV y cómo mejorarlo."""

    resumen: TextoIA
    cobertura: Porcentaje | None
    omisiones: list[Omision]
    mejoras: list[Mejora]
    discrepancias: list[TextoIA]


class Experiencia(BaseModel):
    puesto: TextoIAObligatorio
    empresa: TextoIA
    ubicacion: TextoIA
    periodo: TextoIA
    logros: list[TextoIA]


class Proyecto(BaseModel):
    nombre: TextoIAObligatorio
    descripcion: TextoIA


class Habilidades(BaseModel):
    categoria: TextoIAObligatorio
    elementos: list[TextoIA]


class Formacion(BaseModel):
    titulo: TextoIAObligatorio
    centro: TextoIA
    periodo: TextoIA


COLOR = re.compile(r"#[0-9a-fA-F]{6}")
ClaveSeccion = Literal[
    "contacto", "resumen", "experiencia", "proyectos", "habilidades",
    "educacion", "certificaciones", "idiomas",
]  # fmt: skip
# Un color mal escrito no invalida el CV: se usa el de por defecto.
Color = Annotated[
    str | None,
    BeforeValidator(lambda v: v if isinstance(v, str) and COLOR.fullmatch(v) else None),
]


class Seccion(BaseModel):
    clave: ClaveSeccion
    titulo: Annotated[str, BeforeValidator(lambda v: v.strip()[:60] if isinstance(v, str) else v)]
    columna: Literal["principal", "lateral"]


class Diseno(BaseModel):
    """Aspecto del CV. Con una plantilla, la IA lo deduce de ella."""

    secciones: list[Seccion] = []
    lado_lateral: Literal["izquierda", "derecha"] = "izquierda"
    fuente: Literal["sans", "serif"] = "sans"
    color_principal: Color = None
    fondo_cabecera: Color = None
    fondo_lateral: Color = None
    cabecera_centrada: bool = False
    titulos_mayusculas: bool = False
    titulos_subrayados: bool = True


class CvGenerado(BaseModel):
    idioma: Literal["es", "en"]
    nombre: TextoIAObligatorio
    titular: TextoIA
    contacto: list[TextoIA]
    resumen: TextoIA
    experiencia: list[Experiencia]
    proyectos: list[Proyecto]
    habilidades: list[Habilidades]
    educacion: list[Formacion]
    certificaciones: list[TextoIA]
    idiomas: list[TextoIA]
    avisos: list[TextoIA]
    diseno: Diseno | None = None


def motivo_descarte(oferta: Oferta, prefs: PreferenciasGuardadas) -> str | None:
    """Comprueba los filtros que se pueden verificar sin la IA."""
    if oferta.tipo == "publicacion":
        if "publicaciones" not in prefs.tipos_busqueda:
            return "es una publicación y no se han pedido"
    elif "ofertas" not in prefs.tipos_busqueda:
        return "no es una publicación, lo único que se ha pedido"
    elif not any(p.contiene(oferta.host) for p in [*prefs.portales, *prefs.empresas]):
        return f"«{oferta.host}» no es uno de tus portales ni la web de una de tus empresas"
    if oferta.compatibilidad < prefs.compatibilidad_minima:
        return f"compatibilidad {oferta.compatibilidad}% inferior al mínimo"
    if oferta.modalidad is None:
        if len(set(prefs.modalidades)) < len(get_args(Modalidad)):
            return "modalidad no indicada"
    elif oferta.modalidad not in prefs.modalidades:
        return f"modalidad «{oferta.modalidad}» no aceptada"
    salario = oferta.salario_maximo if oferta.salario_maximo is not None else oferta.salario_minimo
    if salario is None:
        if not prefs.aceptar_salario_no_publicado:
            return "salario no publicado"
    elif salario < prefs.salario_minimo:
        return "salario inferior al mínimo"
    if oferta.fecha_publicacion:
        dias = (date.today() - oferta.fecha_publicacion).days
        if dias > prefs.antiguedad_maxima_dias:
            return f"publicada hace {dias} días"
    excluidas = {t.casefold() for t in prefs.tecnologias_excluidas}
    for tecnologia in oferta.tecnologias:
        if tecnologia.casefold() in excluidas:
            return f"pide algo excluido: «{tecnologia}»"
    return None


def _simplificar(texto: str) -> str:
    sin_tildes = unicodedata.normalize("NFKD", texto.casefold())
    return "".join(c for c in sin_tildes if c.isalnum())


class YaAplicadas:
    """Reconoce las ofertas que ya tienen propuesta, aunque cambie su enlace o estén en otro portal."""

    def __init__(self, ofertas: list[dict[str, Any]]) -> None:
        self._claves = {clave_de_oferta(o["url"]) for o in ofertas}
        # Dónde está publicada cada vacante (puesto y empresa): portal y ubicación.
        self._vacantes: dict[tuple[str, str], set[tuple[str, str]]] = {}
        for o in ofertas:
            vacante = _simplificar(o["puesto"]), _simplificar(o["empresa"])
            self._vacantes.setdefault(vacante, set()).add(self._lugar(o["url"], o["ubicacion"]))

    @staticmethod
    def _lugar(url: str, ubicacion: str) -> tuple[str, str]:
        portal = ".".join((urlsplit(url).hostname or "").split(".")[-2:])
        return portal, _simplificar(ubicacion)

    def __contains__(self, oferta: Oferta) -> bool:
        if oferta.clave in self._claves:
            return True
        empresa = _simplificar(oferta.empresa)
        # Sin el nombre de la empresa no se puede afirmar que sea la misma vacante.
        if not empresa or empresa.startswith(("confidencial", "empresaconfidencial", "empresanoindicada")):
            return False
        portal, ubicacion = self._lugar(oferta.url, oferta.ubicacion)
        # En el mismo portal, otra ubicación es otra vacante. Entre portales se escribe distinto.
        return any(
            portal != otro or ubicacion == donde
            for otro, donde in self._vacantes.get((_simplificar(oferta.puesto), empresa), ())
        )


def validar_ofertas(
    datos: Any, prefs: PreferenciasGuardadas | None = None, aplicadas: YaAplicadas | None = None
) -> tuple[list[Oferta], list[str]]:
    """Devuelve las ofertas válidas, ordenadas, y el motivo de cada descarte.

    Con `prefs` aplica además los filtros de la búsqueda.
    """
    if not isinstance(datos, list):
        raise ValueError("results.json debe contener una lista de ofertas")

    validas: list[Oferta] = []
    descartes: list[str] = []
    ids: set[str] = set()
    for indice, item in enumerate(datos, start=1):
        nombre = f"oferta {indice}"
        if isinstance(item, dict) and item.get("puesto"):
            nombre = f"«{str(item['puesto'])[:100]}» ({str(item.get('empresa'))[:100]})"
        try:
            oferta = Oferta.model_validate(item)
        except ValidationError as exc:
            error = exc.errors()[0]
            campo = ".".join(str(p) for p in error["loc"]) or "oferta"
            descartes.append(f"{nombre}: {campo}: {error['msg']}")
            continue
        motivo = motivo_descarte(oferta, prefs) if prefs else None
        if motivo is None and aplicadas and oferta in aplicadas:
            motivo = "ya tiene una propuesta"
        if motivo is None and (oferta.id in ids or oferta.clave in ids):
            motivo = "duplicada"
        if motivo:
            descartes.append(f"{nombre}: {motivo}")
            continue
        ids.update((oferta.id, oferta.clave))
        if prefs:
            oferta.portal = next(
                (p.nombre for p in [*prefs.portales, *prefs.empresas] if p.contiene(oferta.host)),
                LINKEDIN.nombre,
            )
        validas.append(oferta)

    validas.sort(key=lambda o: o.compatibilidad, reverse=True)
    if prefs and len(validas) > prefs.maximo_resultados:
        descartes.append(f"{len(validas) - prefs.maximo_resultados} ofertas por encima del máximo")
        validas = validas[: prefs.maximo_resultados]
    return validas, descartes
