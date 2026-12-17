import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { api, mensaje } from '../api'
import {
  PROVEEDORES,
  tareaActiva,
  type Diagnostico,
  type NuevaTarea,
  type Preferences,
  type Proveedor,
  type Tarea,
} from '../types'
import { AvisoElegirChrome } from './AvisoElegirChrome'
import { EstadoTarea } from './EstadoTarea'

const INSTALAR: Record<Proveedor, Record<Diagnostico['sistema'], string>> = {
  claude: {
    windows: 'winget install Anthropic.ClaudeCode',
    linux: 'curl -fsSL https://claude.ai/install.sh | bash',
    macos: 'curl -fsSL https://claude.ai/install.sh | bash',
  },
  codex: {
    windows: 'winget install OpenAI.Codex',
    linux: 'npm install -g @openai/codex',
    macos: 'npm install -g @openai/codex',
  },
}
const INICIAR_SESION: Record<Proveedor, string> = { claude: 'claude auth login', codex: 'codex login' }

interface Props {
  prefs: Preferences
  tareas: Tarea[]
  tienePerfil: boolean
  totalCvs: number
  onTarea: (tarea: NuevaTarea) => Promise<boolean>
  onDocumentos: () => void
  onResultados: () => void
}

function Paso({ titulo, estado, listo, children }: { titulo: string; estado: string; listo: boolean; children: ReactNode }) {
  return (
    <li className="space-y-3 py-6 text-sm leading-relaxed">
      <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
        <h3 className="text-base font-semibold">{titulo}</h3>
        <p className={listo ? 'text-acento font-medium' : 'text-tenue'}>{estado}</p>
      </div>
      {children}
    </li>
  )
}

function Orden({ texto }: { texto: string }) {
  const [copiada, setCopiada] = useState(false)
  return (
    <div className="bg-panel border-linea mt-2 flex max-w-prose items-center justify-between gap-3 rounded-md border py-1.5 pr-1.5 pl-3">
      <code className="min-w-0 font-mono text-xs break-all">{texto}</code>
      <button
        onClick={() => navigator.clipboard.writeText(texto).then(() => setCopiada(true), () => {})}
        aria-label={`Copiar la orden ${texto}`}
        className="boton shrink-0 !py-1"
      >
        {copiada ? 'Copiada' : 'Copiar'}
      </button>
    </div>
  )
}

function Importar() {
  const [carpeta, setCarpeta] = useState('')
  const [ocupado, setOcupado] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const importar = async (e: FormEvent) => {
    e.preventDefault()
    setOcupado(true)
    setError(null)
    try {
      await api.importar(carpeta)
      window.location.reload() // cambia todo: preferencias, perfil, resultados y propuestas
    } catch (e) {
      setError(mensaje(e))
      setOcupado(false)
    }
  }
  return (
    <details className="max-w-prose">
      <summary className="text-tenue hover:text-texto">Importar los datos de otra instalación</summary>
      <form onSubmit={importar} className="mt-3 space-y-2">
        <label>
          <span className="etiqueta">Carpeta de la otra instalación</span>
          <input
            required
            value={carpeta}
            onChange={(e) => setCarpeta(e.target.value)}
            spellCheck={false}
            className="campo"
          />
        </label>
        <p className="text-tenue">
          Copia el perfil, los CV, las preferencias, los resultados y las propuestas. La otra instalación no se modifica.
        </p>
        <button disabled={ocupado} className="boton">
          {ocupado ? 'Importando…' : 'Importar datos'}
        </button>
        {error && (
          <p role="alert" className="text-fallo break-words">
            {error}
          </p>
        )}
      </form>
    </details>
  )
}

export function PrimerosPasos({ prefs, tareas, tienePerfil, totalCvs, onTarea, onDocumentos, onResultados }: Props) {
  const [puedeImportar, setPuedeImportar] = useState(false)
  const pedido = useRef(false)
  const diagnostico = tareas.find((t) => t.tipo === 'diagnostico')
  const chrome = tareas.find((t) => t.tipo === 'chrome')
  const comprobando = tareaActiva(diagnostico)

  useEffect(() => void api.instalacion().then((i) => setPuedeImportar(i.importar), () => {}), [])
  // Se comprueba al entrar: lo que hay instalado puede haber cambiado desde la última vez.
  useEffect(() => {
    if (pedido.current || comprobando) return
    pedido.current = true
    void onTarea({ tipo: 'diagnostico' })
  }, [comprobando, onTarea])

  const datos = diagnostico?.resultado
  const listos = (['claude', 'codex'] as const).filter((p) => datos?.agentes[p].sesion)
  const conDatos = tienePerfil || totalCvs > 0
  const conBusqueda = prefs.puestos.length > 0 && prefs.ubicaciones.length > 0
  const conClaude = listos.includes('claude')
  const todo = listos.includes(prefs.proveedor_ia) && conDatos && conBusqueda

  return (
    <section aria-labelledby="titulo-inicio">
      <h2 id="titulo-inicio" className="font-semibold">
        Prepara Job Hunter
      </h2>
      <p className="text-tenue mt-1 max-w-prose text-sm leading-relaxed">
        {todo
          ? 'La aplicación está preparada. Pulsa «Buscar empleo» en la configuración de la búsqueda.'
          : 'Completa los tres primeros pasos para buscar empleo. El cuarto solo es necesario para preparar solicitudes.'}
      </p>

      <ol className="divide-linea border-linea mt-6 divide-y border-y">
        <Paso
          titulo="1. Agente de IA"
          listo={listos.length > 0}
          estado={listos.length ? 'Listo' : comprobando || !diagnostico ? 'Comprobando…' : 'Pendiente'}
        >
          <p className="text-tenue max-w-prose">
            Job Hunter utiliza el agente instalado en tu equipo, con tu cuenta. Basta con uno de los dos; para preparar
            solicitudes en Chrome se necesita Claude Code.
          </p>
          {diagnostico && <EstadoTarea tarea={diagnostico} texto="Comprobando los agentes instalados" />}
          {datos && (
            <ul className="space-y-4">
              {(['claude', 'codex'] as const).map((p) => {
                const agente = datos.agentes[p]
                return (
                  <li key={p}>
                    <p>
                      <span className="font-medium">{PROVEEDORES[p]}</span>
                      <span className={agente.sesion ? 'text-acento ml-3' : 'text-tenue ml-3'}>
                        {agente.sesion
                          ? `Listo, versión ${agente.version}`
                          : agente.version
                            ? 'Instalado, sin sesión iniciada'
                            : 'No encontrado'}
                      </span>
                    </p>
                    {agente.problema && <p className="text-fallo max-w-prose break-words">{agente.problema}</p>}
                    {!agente.sesion && (
                      <>
                        {!agente.version && <Orden texto={INSTALAR[p][datos.sistema]} />}
                        <Orden texto={INICIAR_SESION[p]} />
                      </>
                    )}
                  </li>
                )
              })}
            </ul>
          )}
          {datos && listos.length < 2 && (
            <p className="text-tenue max-w-prose">
              Ejecuta las órdenes en {datos.sistema === 'windows' ? 'PowerShell' : 'un terminal'} y vuelve a comprobarlo.
              Si un agente recién instalado no aparece, cierra Job Hunter y ábrelo de nuevo.
            </p>
          )}
          {listos.length > 0 && !listos.includes(prefs.proveedor_ia) && (
            <p role="alert" className="border-acento max-w-prose rounded-lg border p-4">
              La búsqueda está configurada con {PROVEEDORES[prefs.proveedor_ia]}, que no está listo. Elige{' '}
              {PROVEEDORES[listos[0]]} en «Agente de IA» y guarda los cambios.
            </p>
          )}
          <button disabled={comprobando} onClick={() => onTarea({ tipo: 'diagnostico' })} className="boton">
            Comprobar de nuevo
          </button>
        </Paso>

        <Paso titulo="2. Tu trayectoria" listo={conDatos} estado={conDatos ? 'Listo' : 'Pendiente'}>
          <p className="text-tenue max-w-prose">
            {tienePerfil
              ? 'Tu perfil profesional está guardado.'
              : conDatos
                ? 'Ya hay un CV. Para crear CV adaptados a cada oferta, crea también tu perfil profesional.'
                : 'Sube un CV en PDF o crea tu perfil profesional respondiendo a unas preguntas.'}
          </p>
          <button onClick={onDocumentos} className={`boton ${conDatos ? '' : 'boton-acento'}`}>
            {conDatos ? 'Ver CV y perfil' : 'Añadir CV o perfil'}
          </button>
          {puedeImportar && !conDatos && <Importar />}
        </Paso>

        <Paso titulo="3. Qué empleo buscas" listo={conBusqueda} estado={conBusqueda ? 'Listo' : 'Pendiente'}>
          <p className="text-tenue max-w-prose">
            {conBusqueda
              ? `${prefs.puestos.join(', ')} en ${prefs.ubicaciones.join(', ')}.`
              : 'En la configuración de la búsqueda, indica al menos un puesto y una ubicación y pulsa «Guardar».'}
          </p>
        </Paso>

        <Paso
          titulo="4. Chrome para preparar solicitudes"
          listo={chrome?.estado === 'completada'}
          estado={chrome?.estado === 'completada' ? 'Listo' : 'Opcional'}
        >
          <p className="text-tenue max-w-prose">
            Instala en Chrome la{' '}
            <a
              href="https://claude.ai/chrome"
              target="_blank"
              rel="noopener noreferrer"
              className="text-acento underline underline-offset-4"
            >
              extensión de Claude
            </a>{' '}
            e inicia sesión con la misma cuenta que en Claude Code. Mantén Chrome abierto al comprobarlo. La comprobación
            utiliza una pequeña parte de tu cuota y no abre ninguna página.
          </p>
          {chrome?.estado === 'completada' && chrome.resultado && <p>Conectado: {chrome.resultado.nombre}</p>}
          {chrome && tareaActiva(chrome) && <AvisoElegirChrome logs={chrome.logs} />}
          {chrome && <EstadoTarea tarea={chrome} texto="Comprobando la conexión con Chrome" />}
          <button
            disabled={!conClaude || tareaActiva(chrome)}
            onClick={() => onTarea({ tipo: 'chrome' })}
            className="boton"
          >
            Comprobar la conexión
          </button>
          {datos && !conClaude && <p className="text-tenue">Requiere Claude Code con la sesión iniciada.</p>}
        </Paso>
      </ol>

      {todo && (
        <button onClick={onResultados} className="boton boton-acento mt-6">
          Ir a los resultados
        </button>
      )}
    </section>
  )
}
