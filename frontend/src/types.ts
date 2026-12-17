/** `api`: una IA externa con una API compatible con la de OpenAI. */
export type Proveedor = 'claude' | 'codex' | 'api'
/** Los que se instalan en el equipo. */
export type Agente = Exclude<Proveedor, 'api'>
export type Modalidad = 'remoto' | 'hibrido' | 'presencial'
export type Nivel = 'practicas' | 'junior' | 'mid-level' | 'senior' | 'lead'

export type Uso = 'busqueda' | 'analisis' | 'cv' | 'propuesta'

/** Modelo para cada uso. Vacío: el predeterminado de la CLI. */
export interface Modelos {
  claude: Record<Uso, string>
  codex: Record<Exclude<Uso, 'propuesta'>, string>
  /** Vacío: el de la conexión. */
  api: Record<Exclude<Uso, 'propuesta'>, string>
}

/** Anuncios de los portales o mensajes del muro de empresas y reclutadores en LinkedIn. */
export type TipoBusqueda = 'ofertas' | 'publicaciones'

/** Web de empleo en la que se busca, con sus subdominios. */
export interface Portal {
  nombre: string
  dominio: string
}

export interface Empresa {
  nombre: string
  /** Dominio de su página de empleo, en la que también se buscan ofertas. */
  web: string | null
}

export interface Preferences {
  tipos_busqueda: TipoBusqueda[]
  /** Tienen prioridad en la búsqueda, pero no la limitan. */
  empresas: Empresa[]
  portales: Portal[]
  puestos: string[]
  salario_minimo: number
  moneda: string
  aceptar_salario_no_publicado: boolean
  ubicaciones: string[]
  modalidades: Modalidad[]
  /** Habilidades, herramientas o sectores de cualquier profesión, no solo tecnologías. */
  tecnologias_preferidas: string[]
  tecnologias_excluidas: string[]
  /** Condición en lenguaje natural que interpreta el agente. */
  filtro_personalizado: string
  nivel_experiencia: Nivel[]
  antiguedad_maxima_dias: number
  compatibilidad_minima: number
  maximo_resultados: number
  proveedor_ia: Proveedor
  comparar_automaticamente: boolean
  modelos: Modelos
}

export interface Oferta {
  id: string
  /** La identifica en la aplicación: propuestas, tareas y CV. */
  clave: string
  tipo: 'oferta' | 'publicacion'
  /** En publicaciones, el medio que indican para postular. */
  como_aplicar: string
  /** Nombre del portal en el que está publicada. */
  portal: string
  puesto: string
  empresa: string
  ubicacion: string
  modalidad: Modalidad | null
  salario_minimo: number | null
  salario_maximo: number | null
  fecha_publicacion: string | null
  tecnologias: string[]
  compatibilidad: number
  motivo_compatibilidad: string
  requisitos_faltantes: string[]
  url: string
}

export interface Resultados {
  ofertas: Oferta[]
  /** Cuántas se ocultan porque ya tienen propuesta. */
  aplicadas: number
  descartes: string[]
  error: string | null
}

export type Estado = 'pendiente' | 'buscando' | 'filtrando' | 'completado' | 'error'

export interface Busqueda {
  id: string
  proveedor: Proveedor
  estado: Estado
  creada: string
  fin: string | null
  error: string | null
  total: number | null
  logs: string[]
}

export interface EstadoBusqueda {
  busqueda: Busqueda | null
  ejecutor_conectado: boolean
}

export type EstadoManual = 'enviada' | 'entrevista' | 'oferta' | 'rechazada'
export type EstadoPropuesta =
  | 'creando_cv'
  | 'por_aprobar'
  | 'pendiente'
  | 'preparando'
  | 'requiere_accion'
  | 'lista'
  | 'error'
  | EstadoManual

export interface Propuesta {
  /** La `clave` de la oferta. */
  id: string
  oferta: Oferta
  /** Nulo mientras se crea. */
  cv: { id: string; nombre: string } | null
  estado: EstadoPropuesta
  actualizada: string
  historial: { estado: EstadoPropuesta; fecha: string }[]
  error: string | null
  resumen: string
  pendientes: string[]
  logs: string[]
}

export interface Cv {
  id: string
  nombre: string
  principal: boolean
  creado: string
  generado: boolean
  /** `clave` de la oferta para la que se generó. */
  oferta: string | null
  avisos: string[]
}

/** CV de referencia del que la IA imita el formato. */
export interface Plantilla {
  nombre: string
  creada: string
}

export interface Analisis {
  oferta_completa: boolean
  resumen: string
  /** De mayor a menor compatibilidad. */
  cvs: { cv_id: string; nombre: string; compatibilidad: number; motivo: string }[]
  compatibilidad_perfil: number | null
  requisitos: {
    requisito: string
    obligatorio: boolean
    estado: 'cumple' | 'en_perfil' | 'parcial' | 'falta'
    detalle: string
    impacto: 'alto' | 'medio' | 'bajo'
    mejora: string
  }[]
}

export interface Revision {
  resumen: string
  cobertura: number | null
  omisiones: { experiencia: string; sugerencia: string }[]
  mejoras: { problema: string; propuesta: string }[]
  discrepancias: string[]
}

interface TareaBase<Tipo, Resultado> {
  id: string
  tipo: Tipo
  oferta_id: string | null
  cv_id: string | null
  proveedor: Proveedor
  estado: 'pendiente' | 'en_curso' | 'completada' | 'error'
  creada: string
  error: string | null
  logs: string[]
  /** Se conserva el anterior mientras se repite la tarea. */
  resultado: Resultado | null
}

export interface Pregunta {
  pregunta: string
  ayuda: string
}

export interface Respuesta {
  pregunta: string
  /** Vacía si no se quiso contestar. */
  respuesta: string
}

/** Sin preguntas, el borrador está completo. */
export interface Ronda {
  perfil: string
  preguntas: Pregunta[]
}

export interface PortalRecomendado extends Portal {
  pais: string
  especializado: boolean
  motivo: string
  /** Si la IA pudo leer sus ofertas sin iniciar sesión. */
  acceso: 'abierto' | 'limitado' | 'sin_comprobar'
}

export interface Escaneo {
  resumen: string
  portales: PortalRecomendado[]
  /** Lo que se buscaba al recomendarlos. */
  busca: Pick<Preferences, 'puestos' | 'ubicaciones'>
}

export interface EmpresaRecomendada extends Empresa {
  sector: string
  pais: string
  motivo: string
  /** Si la IA ha visto una vacante reciente de esos puestos. */
  vacantes_confirmadas: boolean
}

export interface EscaneoEmpresas extends Pick<Escaneo, 'resumen' | 'busca'> {
  empresas: EmpresaRecomendada[]
}

export interface Evaluacion {
  oferta: Oferta
  /** Nulo si no se sabe si admite solicitudes. */
  activa: boolean | null
}

export type TareaEmpresas = TareaBase<'empresas', EscaneoEmpresas>
export type TareaEvaluacion = TareaBase<'evaluacion', Evaluacion> & { oferta: { url: string } }
export type TareaPortales = TareaBase<'portales', Escaneo>
/** Perfil redactado a partir de un CV, pendiente de revisar. */
export type TareaPerfil = TareaBase<'perfil', { perfil: string; avisos: string[] }>
/** Compatibilidad de una oferta antes y después de completar el perfil. */
export interface OfertaMejorada {
  oferta_id: string
  inicial: number
  compatibilidad: number
  motivo: string
  pendientes: { requisito: string; motivo: string }[]
}

/** Perfil completado para una o varias ofertas. Sin preguntas, no se puede mejorar más. */
export type TareaMejora = TareaBase<'mejora', Ronda & { cambios: string[]; ofertas: OfertaMejorada[] }> & {
  ofertas: { oferta_id: string; oferta: Oferta }[]
  respuestas: Respuesta[]
  /** Al terminar, además de crear los CV, se aplica con ellos. */
  aplicar: boolean
  aprobar: boolean
}
export type TareaEntrevista = TareaBase<'entrevista', Ronda>

/** Lo que hay instalado en el equipo. */
export interface Diagnostico {
  sistema: 'linux' | 'windows' | 'macos'
  /** `version` es nula si el agente no está instalado. */
  agentes: Record<Agente, { version: string | null; sesion: boolean; problema: string | null }>
}
export type TareaDiagnostico = TareaBase<'diagnostico', Diagnostico>
/** IA externa guardada. La clave no se devuelve nunca. */
export interface IaExterna {
  direccion: string
  modelo: string
  con_clave: boolean
}
export type TareaConexion = TareaBase<'conexion', { modelo: string; herramientas: boolean }>
export type TareaChrome = TareaBase<'chrome', { nombre: string }>
export type TareaAnalisis = TareaBase<'analisis', Analisis>
export type TareaRevision = TareaBase<'revision', Revision>
export type TareaCv = TareaBase<'cv', { cv_id: string }>
export type Tarea =
  | TareaAnalisis
  | TareaRevision
  | TareaCv
  | TareaEntrevista
  | TareaPerfil
  | TareaMejora
  | TareaPortales
  | TareaEmpresas
  | TareaEvaluacion
  | TareaDiagnostico
  | TareaChrome
  | TareaConexion
export type NuevaTarea =
  | { tipo: 'analisis'; oferta_id: string }
  | { tipo: 'revision' | 'perfil'; cv_id: string }
  | { tipo: 'cv'; oferta_id?: string }
  | { tipo: 'portales' | 'empresas' | 'diagnostico' | 'chrome' | 'conexion' }
  | { tipo: 'evaluacion'; url: string; texto: string }
  | { tipo: 'entrevista' | 'mejora'; respuestas: Respuesta[] }

export const tareaActiva = (t: Tarea | undefined) =>
  t?.estado === 'pendiente' || t?.estado === 'en_curso'

/** Por debajo de este porcentaje se ofrece analizar qué experiencia falta. */
export const COMPATIBILIDAD_BAJA = 80

export const ESTADOS_PROPUESTA: Record<EstadoPropuesta, string> = {
  creando_cv: 'Creando el CV',
  por_aprobar: 'CV por aprobar',
  pendiente: 'En cola',
  preparando: 'Preparando',
  requiere_accion: 'Faltan datos',
  lista: 'Lista para enviar',
  error: 'Error',
  enviada: 'Enviada',
  entrevista: 'Entrevista',
  oferta: 'Oferta recibida',
  rechazada: 'Rechazada',
}

/** Claude tiene trabajo pendiente con ella, sin que haga falta la persona. */
export const enPreparacion = (p: Propuesta) => ['creando_cv', 'pendiente', 'preparando'].includes(p.estado)

export interface ParejaCv {
  oferta_id: string
  cv_id?: string
}

/** Cómo aplicar a varias ofertas a la vez. */
export interface OpcionesLote {
  /** Un CV nuevo adaptado a cada oferta, en lugar del indicado. */
  crear_cv: boolean
  /** Con `crear_cv`: esperar a que se revise cada uno. */
  aprobar: boolean
}

/** Ofertas que admite una mejora de compatibilidad. Coincide con el límite del backend. */
export const MAX_MEJORA = 20

/** CV con el que se aplica si no se elige otro: el creado para la oferta o el de por defecto. */
export const cvSugerido = (oferta: Oferta, cvs: Cv[]) =>
  cvs.find((c) => c.oferta === oferta.clave) ?? cvs.find((c) => c.principal)

/** Si las recomendaciones se hicieron para otros puestos o ubicaciones. */
export const escaneoAntiguo = ({ busca }: Pick<Escaneo, 'busca'>, { puestos, ubicaciones }: Preferences) =>
  JSON.stringify([busca.puestos, busca.ubicaciones]) !== JSON.stringify([puestos, ubicaciones])

export const PROVEEDORES: Record<Proveedor, string> = {
  claude: 'Claude Code',
  codex: 'Codex',
  api: 'IA externa por API',
}

export const USOS: Record<Uso, string> = {
  busqueda: 'Buscar ofertas',
  analisis: 'Comparar y analizar',
  cv: 'Crear y revisar CV y perfil',
  propuesta: 'Preparar propuestas',
}

/** Modelos que se ofrecen; cualquier otro se puede escribir a mano. */
export const MODELOS: Record<Proveedor, Record<string, string>> = {
  claude: {
    'claude-fable-5-2': 'Fable 5.2, el más capaz (puede requerir créditos)',
    'claude-opus-5-5': 'Opus 5.5, equilibrado',
    'claude-sonnet-5-5': 'Sonnet 5.5, económico',
    'claude-haiku-5-5': 'Haiku 5.5, el de menor coste',
  },
  codex: {
    'gpt-6.3-astra': 'GPT-6.3 Astra, el más capaz',
    'gpt-6.2-sol': 'GPT-6.2 Sol, rápido',
    'gpt-6-luna': 'GPT-6 Luna, económico',
  },
  api: {},
}

/** Coinciden con los valores por defecto del backend (`models.py`). */
export const RECOMENDADOS: Modelos = {
  claude: {
    busqueda: 'claude-sonnet-5-5',
    analisis: 'claude-opus-5-5',
    cv: 'claude-opus-5-5',
    propuesta: 'claude-opus-5-5',
  },
  codex: { busqueda: 'gpt-6.2-sol', analisis: 'gpt-6.3-astra', cv: 'gpt-6.3-astra' },
  api: { busqueda: '', analisis: '', cv: '' },
}

export const TIPOS_BUSQUEDA: Record<TipoBusqueda, string> = {
  ofertas: 'Ofertas de empleo',
  publicaciones: 'Publicaciones en LinkedIn',
}

export const MODALIDADES: Record<Modalidad, string> = {
  remoto: 'Remoto',
  hibrido: 'Híbrido',
  presencial: 'Presencial',
}

export const NIVELES: Record<Nivel, string> = {
  practicas: 'Prácticas',
  junior: 'Junior',
  'mid-level': 'Intermedio',
  senior: 'Senior',
  lead: 'Jefatura',
}

export const estaActiva = (b: Busqueda | null | undefined) =>
  b != null && ['pendiente', 'buscando', 'filtrando'].includes(b.estado)
