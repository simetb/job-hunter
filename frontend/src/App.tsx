import { useCallback, useEffect, useState } from 'react'
import { api, mensaje } from './api'
import { Ajustes } from './components/Ajustes'
import { ConexionIa } from './components/ConexionIa'
import { Configuracion } from './components/Configuracion'
import { Empresas } from './components/Empresas'
import { Evaluar } from './components/Evaluar'
import { Documentos } from './components/Documentos'
import { Mejora } from './components/Mejora'
import { Navegador } from './components/Navegador'
import { PrimerosPasos } from './components/PrimerosPasos'
import { Progreso } from './components/Progreso'
import { Propuestas } from './components/Propuestas'
import { Resultados } from './components/Resultados'
import {
  enPreparacion,
  estaActiva,
  tareaActiva,
  type Cv,
  type EstadoBusqueda,
  type EstadoManual,
  type NuevaTarea,
  type OpcionesLote,
  type ParejaCv,
  type Plantilla,
  type Preferences,
  type Propuesta,
  type Resultados as Datos,
  type Tarea,
} from './types'

const VISTAS = {
  inicio: 'Primeros pasos',
  resultados: 'Resultados',
  evaluar: 'Evaluar oferta',
  mejora: 'Maximizar compatibilidad',
  propuestas: 'Propuestas aplicadas',
  documentos: 'CV y perfil',
  ajustes: 'Ajustes',
} as const

export default function App() {
  const [prefs, setPrefs] = useState<Preferences | null>(null)
  const [estado, setEstado] = useState<EstadoBusqueda | null>(null)
  const [resultados, setResultados] = useState<Datos | null>(null)
  const [propuestas, setPropuestas] = useState<Propuesta[]>([])
  const [cvs, setCvs] = useState<Cv[]>([])
  const [tareas, setTareas] = useState<Tarea[]>([])
  const [perfil, setPerfil] = useState<string | null>(null)
  const [plantilla, setPlantilla] = useState<Plantilla | null>(null)
  const [vista, setVista] = useState<keyof typeof VISTAS>('resultados')
  const [error, setError] = useState<string | null>(null)
  const [errorAccion, setErrorAccion] = useState<string | null>(null)

  const activa = estaActiva(estado?.busqueda)
  const rapido = activa || propuestas.some(enPreparacion) || tareas.some(tareaActiva)

  const actuar = <T,>(peticion: Promise<T>, aplicar: (datos: T) => void) => {
    setErrorAccion(null)
    return peticion.then(
      (datos) => {
        aplicar(datos)
        return true
      },
      (e) => {
        setErrorAccion(mensaje(e))
        return false
      },
    )
  }
  const preparar = (id: string, cv: string) => actuar(api.prepararPropuesta(id, cv), setPropuestas)
  const prepararVarias = async (elegidas: ParejaCv[], opciones: OpcionesLote) => {
    const creadas = await actuar(api.prepararVarias(elegidas, opciones), setPropuestas)
    if (creadas) setVista('propuestas')
    return creadas
  }
  const cambiar = (id: string, nuevo: EstadoManual) => actuar(api.cambiarPropuesta(id, nuevo), setPropuestas)
  const crearTarea = (tarea: NuevaTarea) => actuar(api.crearTarea(tarea), setTareas)

  const escaneo = tareas.find((t) => t.tipo === 'portales')
  const escaneoEmpresas = tareas.find((t) => t.tipo === 'empresas')
  const evaluaciones = tareas.filter((t) => t.tipo === 'evaluacion')

  const mejora = tareas.find((t) => t.tipo === 'mejora')

  const ver = (nueva: keyof typeof VISTAS) => {
    setErrorAccion(null)
    setVista(nueva)
  }
  /** Lleva a donde se sube el documento que hace falta y explica para qué. */
  const pedirDocumento = (motivo: string) => {
    ver('documentos')
    setErrorAccion(motivo)
  }
  const mejorar = async (ofertas: string[], aplicar: boolean, aprobar: boolean) => {
    if (mejora) {
      ver('mejora')
      const misma = ofertas.length === 1 && mejora.ofertas.some((o) => o.oferta_id === ofertas[0])
      if (!misma) setErrorAccion('Termina o descarta esta mejora antes de empezar otra.')
      return false
    }
    const creada = await actuar(api.mejorar(ofertas, aplicar, aprobar), setTareas)
    if (creada) setVista('mejora')
    return creada
  }
  const cuenta = {
    inicio: null,
    resultados: resultados?.ofertas.length ?? 0,
    evaluar: evaluaciones.length,
    mejora: null,
    propuestas: propuestas.length,
    documentos: cvs.length,
    ajustes: null,
  }

  const preparada = !!prefs?.puestos.length && !!prefs.ubicaciones.length && (!!perfil || cvs.length > 0)
  // La de la mejora solo está mientras hay una; la de los primeros pasos, hasta completarlos o si se abre.
  const pestanas = (Object.keys(VISTAS) as (keyof typeof VISTAS)[]).filter(
    (v) => (v !== 'mejora' || mejora) && (v !== 'inicio' || vista === 'inicio' || (prefs && perfil !== null && !preparada)),
  )

  const cargarPreferencias = useCallback(
    () =>
      api.preferencias().then(
        (nuevas) => {
          setPrefs(nuevas)
          if (!nuevas.puestos.length) setVista('inicio') // recién instalada
        },
        (e) => setError(mensaje(e)),
      ),
    [],
  )
  useEffect(() => void cargarPreferencias(), [cargarPreferencias])
  useEffect(() => void api.perfil().then(setPerfil, (e) => setError(mensaje(e))), [])

  useEffect(() => void api.plantilla().then(setPlantilla, (e) => setError(mensaje(e))), [])

  // Estado: cada segundo si hay trabajo en marcha, cada cinco en reposo.
  useEffect(() => {
    let vigente = true
    const consultar = () =>
      Promise.all([api.estado(), api.propuestas(), api.cvs(), api.tareas()]).then(
        ([nuevo, nuevas, nuevosCvs, nuevasTareas]) => {
          if (!vigente) return
          setEstado(nuevo)
          setPropuestas(nuevas)
          setCvs(nuevosCvs)
          setTareas(nuevasTareas)
          setError(null)
        },
        (e) => vigente && setError(mensaje(e)),
      )
    consultar()
    const temporizador = setInterval(consultar, rapido ? 1000 : 5000)
    return () => {
      vigente = false
      clearInterval(temporizador)
    }
  }, [rapido])

  // Resultados: al abrir la página, al terminar una búsqueda y al cambiar las propuestas, que los ocultan.
  const fin = estado?.busqueda?.fin
  const conPropuesta = propuestas.map((p) => p.id).join()
  useEffect(() => {
    api.resultados().then(setResultados, (e) => setError(mensaje(e)))
  }, [fin, conPropuesta])

  return (
    <div className="lg:grid lg:h-dvh lg:grid-cols-[25rem_1fr]">
      <aside className="border-linea bg-panel lg:min-h-0 lg:border-r">
        {prefs ? (
          <Configuracion
            inicial={prefs}
            buscando={activa}
            cvPrincipal={cvs.find((c) => c.principal)}
            tienePerfil={!!perfil}
            onGestionar={() => ver('documentos')}
            onAjustes={() => ver('ajustes')}
            onRecomendar={async () => {
              ver('ajustes')
              if (!tareaActiva(escaneo)) await crearTarea({ tipo: 'portales' })
            }}
            onRecomendarEmpresas={async () => {
              ver('ajustes')
              if (!tareaActiva(escaneoEmpresas)) await crearTarea({ tipo: 'empresas' })
            }}
            onGuardado={setPrefs}
            onBuscar={async () => setEstado(await api.buscar())}
          />
        ) : (
          <div className="text-tenue p-6 text-sm">
            <p>{error ?? 'Cargando preferencias…'}</p>
            {error && (
              <button onClick={cargarPreferencias} className="text-acento mt-3 underline">
                Reintentar
              </button>
            )}
          </div>
        )}
      </aside>

      {/* relative: sin él, los elementos sr-only alargan la página fuera del panel. */}
      <main className="relative lg:min-h-0 lg:overflow-y-auto">
        <div className="mx-auto max-w-4xl space-y-8 p-5 sm:p-8">
          {error && prefs && (
            <p role="alert" className="border-fallo text-fallo rounded-md border px-4 py-3 text-sm">
              {error}
            </p>
          )}
          {estado && <Progreso estado={estado} />}

          <nav aria-label="Secciones" className="border-linea flex flex-wrap gap-x-6 border-b">
            {pestanas.map((v) => (
              <button
                key={v}
                aria-current={vista === v ? 'page' : undefined}
                onClick={() => ver(v)}
                className="text-tenue hover:text-texto aria-[current]:border-acento aria-[current]:text-texto -mb-px border-b-2 border-transparent pb-3 text-lg font-semibold"
              >
                {VISTAS[v]}
                {cuenta[v] !== null && (
                  <span className="text-tenue ml-2 text-sm font-normal tabular-nums">{cuenta[v]}</span>
                )}
              </button>
            ))}
          </nav>

          {errorAccion && (
            <p role="alert" className="text-fallo text-sm">
              {errorAccion}
            </p>
          )}

          {vista === 'inicio' && prefs && perfil !== null && (
            <PrimerosPasos
              prefs={prefs}
              tareas={tareas}
              tienePerfil={!!perfil}
              totalCvs={cvs.length}
              onTarea={crearTarea}
              onProveedor={(proveedor) => actuar(api.guardarProveedor(proveedor), setPrefs)}
              onDocumentos={() => ver('documentos')}
              onResultados={() => ver('resultados')}
            />
          )}
          {vista === 'documentos' && perfil !== null && (
            <Documentos
              cvs={cvs}
              tareas={tareas}
              perfil={perfil}
              plantilla={plantilla}
              onPlantilla={(archivo) => actuar(api.subirPlantilla(archivo), setPlantilla)}
              onQuitarPlantilla={() => actuar(api.quitarPlantilla(), () => setPlantilla(null))}
              onPerfil={(texto) => actuar(api.guardarPerfil(texto), setPerfil)}
              onPerfilDesdeCv={async (archivo) => {
                let nuevo = ''
                // El último CV añadido es el primero de la lista.
                const subido = await actuar(api.subirCv(archivo), (lista) => {
                  setCvs(lista)
                  nuevo = lista[0].id
                })
                return subido && crearTarea({ tipo: 'perfil', cv_id: nuevo })
              }}
              onGuardarBorrador={() =>
                actuar(api.guardarBorrador(), (nuevo) => {
                  setPerfil(nuevo)
                  setTareas((actuales) => actuales.filter((t) => t.tipo !== 'perfil'))
                })
              }
              onDescartarBorrador={() => actuar(api.descartarBorrador(), setTareas)}
              onSubir={(archivo) => actuar(api.subirCv(archivo), setCvs)}
              onPrincipal={(id) => actuar(api.hacerPrincipal(id), setCvs)}
              onQuitar={(id) => actuar(api.quitarCv(id), setCvs)}
              onTarea={crearTarea}
              onGuardarEntrevista={() =>
                actuar(api.guardarEntrevista(), (nuevo) => {
                  setPerfil(nuevo)
                  setTareas((actuales) => actuales.filter((t) => t.tipo !== 'entrevista'))
                })
              }
              onDescartarEntrevista={() => actuar(api.descartarEntrevista(), setTareas)}
            />
          )}
          {vista === 'ajustes' && prefs && (
            <div className="space-y-14">
              <section aria-labelledby="titulo-ia" className="space-y-3">
                <h2 id="titulo-ia" className="font-semibold">
                  IA externa
                </h2>
                <ConexionIa tareas={tareas} onTarea={crearTarea} />
              </section>
              <Ajustes
                prefs={prefs}
                escaneo={escaneo}
                onPortales={(portales) => actuar(api.guardarPortales(portales), setPrefs)}
                onRecomendar={() => crearTarea({ tipo: 'portales' })}
              />
              <Empresas
                prefs={prefs}
                escaneo={escaneoEmpresas}
                onEmpresas={(empresas) => actuar(api.guardarEmpresas(empresas), setPrefs)}
                onRecomendar={() => crearTarea({ tipo: 'empresas' })}
              />
              <Navegador />
              <section aria-labelledby="titulo-instalacion" className="space-y-3">
                <h2 id="titulo-instalacion" className="font-semibold">
                  Instalación
                </h2>
                <p className="text-tenue max-w-prose text-sm leading-relaxed">
                  Elige la IA que se utiliza y comprueba su conexión y la de Chrome.
                </p>
                <button onClick={() => ver('inicio')} className="boton">
                  Comprobar la instalación
                </button>
              </section>
            </div>
          )}
          {vista === 'mejora' &&
            (mejora ? (
              <Mejora
                tarea={mejora}
                tareas={tareas}
                onResponder={(respuestas) => crearTarea({ tipo: 'mejora', respuestas })}
                onTerminar={(ofertas) =>
                  actuar(api.terminarMejora(ofertas), (fin) => {
                    setPerfil(fin.perfil)
                    setTareas(fin.tareas)
                    setPropuestas(fin.propuestas)
                    const enResultados = resultados?.ofertas.some((o) => ofertas.includes(o.clave))
                    setVista(
                      !ofertas.length ? 'documentos' : mejora.aplicar ? 'propuestas' : enResultados ? 'resultados' : 'evaluar',
                    )
                  })
                }
                onDescartar={() =>
                  actuar(api.descartarMejora(), (nuevas) => {
                    setTareas(nuevas)
                    setVista('resultados')
                  })
                }
              />
            ) : (
              <p className="text-tenue text-sm">No hay ninguna mejora de compatibilidad en curso.</p>
            ))}
          {vista === 'evaluar' && (
            <Evaluar
              evaluaciones={evaluaciones}
              moneda={prefs?.moneda ?? 'EUR'}
              propuestas={propuestas}
              cvs={cvs}
              tareas={tareas}
              tienePerfil={!!perfil}
              onPreparar={preparar}
              onFaltaDocumento={pedirDocumento}
              onTarea={crearTarea}
              onMejorar={mejorar}
              onQuitar={(id) => actuar(api.quitarEvaluacion(id), setTareas)}
              onVerPropuestas={() => ver('propuestas')}
            />
          )}
          {vista === 'propuestas' && (
            <Propuestas
              propuestas={propuestas}
              cvs={cvs}
              moneda={prefs?.moneda ?? 'EUR'}
              onPreparar={preparar}
              onCambiar={cambiar}
              onAprobar={(aprobadas) => actuar(api.aprobarCv(aprobadas), setPropuestas)}
              onQuitarDeLaCola={(id) => actuar(api.quitarDeLaCola(id), setPropuestas)}
            />
          )}
          {vista === 'resultados' && resultados && (
            <Resultados
              datos={resultados}
              moneda={prefs?.moneda ?? 'EUR'}
              haBuscado={estado?.busqueda?.estado === 'completado'}
              propuestas={propuestas}
              cvs={cvs}
              tareas={tareas}
              tienePerfil={!!perfil}
              onPreparar={preparar}
              onPrepararVarias={prepararVarias}
              onFaltaDocumento={pedirDocumento}
              onTarea={crearTarea}
              onMejorar={mejorar}
              onVerPropuestas={() => ver('propuestas')}
            />
          )}
        </div>
      </main>
    </div>
  )
}
