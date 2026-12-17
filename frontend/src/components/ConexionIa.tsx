import { useEffect, useState, type FormEvent } from 'react'
import { api, mensaje } from '../api'
import { tareaActiva, type IaExterna, type NuevaTarea, type Tarea } from '../types'
import { EstadoTarea } from './EstadoTarea'

/** Servicios habituales. Vale cualquier otro compatible. */
const SERVICIOS: Record<string, string> = {
  OpenAI: 'https://api.openai.com/v1',
  OpenRouter: 'https://openrouter.ai/api/v1',
  'Google Gemini': 'https://generativelanguage.googleapis.com/v1beta/openai',
  Mistral: 'https://api.mistral.ai/v1',
  Groq: 'https://api.groq.com/openai/v1',
  'Ollama, en este equipo': 'http://localhost:11434/v1',
}

interface Props {
  tareas: Tarea[]
  onTarea: (tarea: NuevaTarea) => Promise<boolean>
}

/** Dirección, modelo y clave de la IA externa, con su comprobación. */
export function ConexionIa({ tareas, onTarea }: Props) {
  const [guardada, setGuardada] = useState<IaExterna | null>(null)
  const [direccion, setDireccion] = useState('')
  const [modelo, setModelo] = useState('')
  const [clave, setClave] = useState('')
  const [ocupado, setOcupado] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const prueba = tareas.find((t) => t.tipo === 'conexion')

  const mostrar = (conexion: IaExterna | null) => {
    setGuardada(conexion)
    setDireccion(conexion?.direccion ?? '')
    setModelo(conexion?.modelo ?? '')
    setClave('')
  }
  useEffect(() => void api.iaExterna().then(mostrar, (e) => setError(mensaje(e))), [])

  const ejecutar = async (accion: () => Promise<void>) => {
    setOcupado(true)
    setError(null)
    await accion().catch((e) => setError(mensaje(e)))
    setOcupado(false)
  }
  const guardar = (e: FormEvent) => {
    e.preventDefault()
    void ejecutar(async () => {
      mostrar(await api.guardarIaExterna({ direccion, modelo: modelo.trim(), clave: clave.trim() || null }))
      await onTarea({ tipo: 'conexion' })
    })
  }
  const conservaClave = guardada?.con_clave && guardada.direccion === direccion

  return (
    <form onSubmit={guardar} className="max-w-prose space-y-4 text-sm leading-relaxed">
      <p className="text-tenue">
        Se utiliza al elegir «IA externa por API» en la configuración. Admite cualquier servicio compatible con la API de OpenAI, también los modelos instalados en este equipo. Tu
        perfil, tus CV y las ofertas se envían al servicio que indiques, que puede cobrarte el uso. Los modelos
        pequeños pueden inventar datos: revisa con atención los perfiles y CV que generen.
      </p>
      <label className="block">
        <span className="etiqueta">Servicio</span>
        <select
          value={Object.values(SERVICIOS).includes(direccion) ? direccion : ''}
          onChange={(e) => setDireccion(e.target.value)}
          className="campo"
        >
          <option value="">Otro</option>
          {Object.entries(SERVICIOS).map(([nombre, url]) => (
            <option key={url} value={url}>
              {nombre}
            </option>
          ))}
        </select>
      </label>
      <label className="block">
        <span className="etiqueta">Dirección de la API</span>
        <input
          required
          type="url"
          maxLength={300}
          value={direccion}
          onChange={(e) => setDireccion(e.target.value)}
          placeholder="https://api.ejemplo.com/v1"
          spellCheck={false}
          className="campo"
        />
      </label>
      <label className="block">
        <span className="etiqueta">Modelo</span>
        <input
          required
          maxLength={120}
          pattern="[A-Za-z0-9@][A-Za-z0-9._:\/@\[\]\-]*"
          title="Nombre del modelo tal como lo indica el servicio, sin espacios"
          value={modelo}
          onChange={(e) => setModelo(e.target.value)}
          spellCheck={false}
          className="campo"
        />
      </label>
      <label className="block">
        <span className="etiqueta">Clave de la API</span>
        <input
          type="password"
          autoComplete="off"
          maxLength={500}
          value={clave}
          onChange={(e) => setClave(e.target.value)}
          placeholder={conservaClave ? 'Guardada. Escribe otra para cambiarla' : ''}
          aria-describedby="ayuda-clave"
          className="campo"
        />
        <span id="ayuda-clave" className="text-tenue mt-1.5 block">
          Se guarda sin cifrar en este equipo, en un archivo que solo puede leer tu usuario. Los modelos locales no suelen
          necesitarla.
        </span>
      </label>
      <div className="flex flex-wrap gap-2">
        <button disabled={ocupado || tareaActiva(prueba)} className="boton boton-acento">
          Guardar y comprobar
        </button>
        {guardada && (
          <button
            type="button"
            disabled={ocupado}
            onClick={() => ejecutar(async () => mostrar(await api.quitarIaExterna()))}
            className="boton"
          >
            Eliminar conexión
          </button>
        )}
      </div>
      {error && (
        <p role="alert" className="text-fallo break-words">
          {error}
        </p>
      )}
      {guardada && prueba && <EstadoTarea tarea={prueba} texto="Comprobando la conexión" />}
      {guardada && prueba?.estado === 'completada' && prueba.resultado && (
        <p role="status" className={prueba.resultado.herramientas ? 'text-acento' : 'text-fallo'}>
          {prueba.resultado.herramientas
            ? `Conexión correcta con ${prueba.resultado.modelo}.`
            : `${prueba.resultado.modelo} responde, pero no utilizó la herramienta de prueba. Puede crear y revisar CV; para buscar ofertas, elige un modelo compatible con herramientas.`}
        </p>
      )}
    </form>
  )
}
