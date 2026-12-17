import type {
  Cv,
  Empresa,
  IaExterna,
  EstadoBusqueda,
  EstadoManual,
  NuevaTarea,
  OpcionesLote,
  ParejaCv,
  Plantilla,
  Portal,
  Preferences,
  Propuesta,
  Proveedor,
  Resultados,
  Tarea,
} from './types'

async function pedir<T>(ruta: string, opciones?: RequestInit): Promise<T> {
  let respuesta: Response
  try {
    respuesta = await fetch(`/api/${ruta}`, opciones)
  } catch {
    throw new Error('No hay conexión con el backend. Comprueba que la aplicación está arrancada.')
  }
  const cuerpo = await respuesta.json().catch(() => null)
  if (respuesta.ok) return cuerpo as T

  const detalle = cuerpo?.detail
  if (typeof detalle === 'string') throw new Error(detalle)
  if (Array.isArray(detalle)) {
    // Errores de validación de FastAPI
    throw new Error(
      detalle
        .map((e) => {
          const campo = e.loc.slice(1).join('.')
          const motivo = e.msg.replace(/^Value error, /, '')
          return campo === 'url' ? `El enlace ${motivo}.` : `${campo}: ${motivo}`
        })
        .join('; '),
    )
  }
  throw new Error(`El backend respondió con un error ${respuesta.status}.`)
}

const json = (method: string, datos: unknown): RequestInit => ({
  method,
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(datos),
})

const pdf = (method: string, archivo: File): RequestInit => ({
  method,
  headers: { 'Content-Type': 'application/pdf', 'X-Nombre': encodeURIComponent(archivo.name.slice(-120)) },
  body: archivo,
})

export const api = {
  abrirEnlace: (url: string) => pedir<null>('installation/open-link', json('POST', { url })),
  instalacion: () => pedir<{ importar: boolean }>('installation'),
  importar: (carpeta: string) => pedir<null>('installation/import', json('POST', { carpeta })),
  navegador: () => pedir<{ id: string; nombre: string } | null>('browser'),
  olvidarNavegador: () => pedir<null>('browser', { method: 'DELETE' }),
  preferencias: () => pedir<Preferences>('preferences'),
  guardarPreferencias: (prefs: Preferences) => pedir<Preferences>('preferences', json('PUT', prefs)),
  guardarPortales: (portales: Portal[]) => pedir<Preferences>('preferences/portales', json('PUT', { portales })),
  guardarEmpresas: (empresas: Empresa[]) => pedir<Preferences>('preferences/empresas', json('PUT', { empresas })),
  guardarProveedor: (proveedor: Proveedor) =>
    pedir<Preferences>('preferences/proveedor', json('PUT', { proveedor })),
  iaExterna: () => pedir<IaExterna | null>('external-ai'),
  /** Con `clave` nula se conserva la guardada, si la dirección no cambia. */
  guardarIaExterna: (datos: { direccion: string; modelo: string; clave: string | null }) =>
    pedir<IaExterna>('external-ai', json('PUT', datos)),
  quitarIaExterna: () => pedir<null>('external-ai', { method: 'DELETE' }),
  cvs: () => pedir<Cv[]>('cvs'),
  subirCv: (archivo: File) => pedir<Cv[]>('cvs', pdf('POST', archivo)),
  plantilla: () => pedir<Plantilla | null>('template'),
  subirPlantilla: (archivo: File) => pedir<Plantilla | null>('template', pdf('PUT', archivo)),
  quitarPlantilla: () => pedir<null>('template', { method: 'DELETE' }),
  hacerPrincipal: (id: string) => pedir<Cv[]>(`cvs/${id}/principal`, { method: 'PUT' }),
  quitarCv: (id: string) => pedir<Cv[]>(`cvs/${id}`, { method: 'DELETE' }),
  perfil: () => pedir<{ contenido: string }>('profile').then((r) => r.contenido),
  guardarPerfil: (contenido: string) =>
    pedir<{ contenido: string }>('profile', json('PUT', { contenido })).then((r) => r.contenido),
  guardarEntrevista: () =>
    pedir<{ contenido: string }>('profile/interview/save', { method: 'POST' }).then((r) => r.contenido),
  descartarEntrevista: () => pedir<Tarea[]>('profile/interview', { method: 'DELETE' }),
  guardarBorrador: () =>
    pedir<{ contenido: string }>('profile/draft/save', { method: 'POST' }).then((r) => r.contenido),
  descartarBorrador: () => pedir<Tarea[]>('profile/draft', { method: 'DELETE' }),
  tareas: () => pedir<Tarea[]>('tasks'),
  crearTarea: (tarea: NuevaTarea) => pedir<Tarea[]>('tasks', json('POST', tarea)),
  mejorar: (ofertas: string[], aplicar: boolean, aprobar: boolean) =>
    pedir<Tarea[]>('improvements', json('POST', { ofertas, aplicar, aprobar })),
  terminarMejora: (ofertas: string[]) =>
    pedir<{ perfil: string; tareas: Tarea[]; propuestas: Propuesta[] }>('improvements/save', json('POST', { ofertas })),
  descartarMejora: () => pedir<Tarea[]>('improvements', { method: 'DELETE' }),
  quitarEvaluacion: (oferta: string) => pedir<Tarea[]>(`evaluations/${oferta}`, { method: 'DELETE' }),
  estado: () => pedir<EstadoBusqueda>('search'),
  buscar: () => pedir<EstadoBusqueda>('search', { method: 'POST' }),
  propuestas: () => pedir<Propuesta[]>('applications'),
  prepararPropuesta: (oferta_id: string, cv_id: string) =>
    pedir<Propuesta[]>('applications', json('POST', { oferta_id, cv_id })),
  prepararVarias: (candidaturas: ParejaCv[], opciones: OpcionesLote) =>
    pedir<Propuesta[]>('applications/batch', json('POST', { candidaturas, ...opciones })),
  aprobarCv: (candidaturas: ParejaCv[]) =>
    pedir<Propuesta[]>('applications/approve', json('POST', { candidaturas })),
  quitarDeLaCola: (id: string) => pedir<Propuesta[]>(`applications/${id}`, { method: 'DELETE' }),
  cambiarPropuesta: (id: string, estado: EstadoManual) =>
    pedir<Propuesta[]>(`applications/${id}`, json('PATCH', { estado })),
  resultados: () => pedir<Resultados>('results'),
}

export const URL_PLANTILLA = '/api/template/pdf'
export const urlCv = (id: string) => `/api/cvs/${id}/pdf`

export const mensaje = (error: unknown) => (error instanceof Error ? error.message : String(error))
