import { useState, type FormEvent } from 'react'
import { escaneoAntiguo, tareaActiva, type Portal, type Preferences, type TareaPortales } from '../types'
import { EstadoTarea } from './EstadoTarea'

const MAX_PORTALES = 10

const ACCESO = {
  abierto: 'Sus ofertas se pueden leer sin iniciar sesión.',
  limitado: 'Bloquea a la IA o pide iniciar sesión: puede dar pocos resultados. Si un agente no obtiene resultados, se recomienda utilizar el otro.',
  sin_comprobar: 'No se ha podido comprobar si la IA puede leer sus ofertas.',
}

export const dominioDe = (texto: string) =>
  texto
    .trim()
    .toLowerCase()
    .replace(/^[a-z]+:\/\//, '')
    .split('/')[0]
    .replace(/^www\./, '')

/** «cl.computrabajo.com» es «Computrabajo». */
function nombreDe(dominio: string) {
  const nombre = dominio
    .split('.')
    .slice(0, -1)
    .reduce((a, b) => (b.length >= a.length ? b : a), '')
  return nombre.charAt(0).toUpperCase() + nombre.slice(1)
}

interface Props {
  prefs: Preferences
  escaneo: TareaPortales | undefined
  onPortales: (portales: Portal[]) => Promise<boolean>
  onRecomendar: () => void
}

export function Ajustes({ prefs, escaneo, onPortales, onRecomendar }: Props) {
  const { portales, puestos, ubicaciones } = prefs
  const [web, setWeb] = useState('')
  const [guardando, setGuardando] = useState(false)
  const lleno = portales.length >= MAX_PORTALES
  const tiene = (dominio: string) => portales.some((p) => p.dominio === dominio)
  const repetido = tiene(dominioDe(web))

  const guardar = async (nuevos: Portal[]) => {
    setGuardando(true)
    const guardado = await onPortales(nuevos)
    setGuardando(false)
    return guardado
  }
  const anadir = async (e: FormEvent) => {
    e.preventDefault()
    const dominio = dominioDe(web)
    if (await guardar([...portales, { nombre: nombreDe(dominio) || dominio, dominio }])) setWeb('')
  }

  return (
    <div className="space-y-10">
      <section aria-labelledby="titulo-portales" className="space-y-3">
        <h2 id="titulo-portales" className="font-semibold">
          Portales en los que se busca
        </h2>
        <ul className="divide-linea border-linea max-w-prose divide-y border-y">
          {portales.map((p) => (
            <li key={p.dominio} className="flex items-center justify-between gap-4 py-3 text-sm">
              <div className="min-w-0">
                <p className="font-medium break-words">{p.nombre}</p>
                <p className="text-tenue break-words">{p.dominio}</p>
              </div>
              {portales.length > 1 && (
                <button
                  disabled={guardando}
                  onClick={() => guardar(portales.filter((x) => x !== p))}
                  aria-label={`Quitar ${p.nombre}`}
                  className="text-tenue hover:text-fallo shrink-0 px-2 underline underline-offset-4"
                >
                  Quitar
                </button>
              )}
            </li>
          ))}
        </ul>
        <form onSubmit={anadir} className="max-w-prose">
          <label htmlFor="web-portal" className="etiqueta">
            Añadir otra web
          </label>
          <div className="flex gap-2">
            <input
              id="web-portal"
              required
              maxLength={200}
              value={web}
              disabled={lleno}
              onChange={(e) => setWeb(e.target.value)}
              placeholder="infojobs.net"
              autoCapitalize="none"
              spellCheck={false}
              aria-describedby="ayuda-portal"
              className="campo"
            />
            <button disabled={guardando || lleno || repetido} className="boton">
              Añadir
            </button>
          </div>
          <p id="ayuda-portal" className="text-tenue mt-1.5 text-sm">
            {lleno
              ? `Se ha alcanzado el máximo de ${MAX_PORTALES} portales. Elimina uno para añadir otro.`
              : repetido
                ? 'Ese portal ya está en la lista.'
                : 'Un mayor número de portales aumenta la duración de la búsqueda y reduce las ofertas revisadas en cada uno.'}
          </p>
        </form>
      </section>

      <section aria-labelledby="titulo-recomendados" className="space-y-3">
        <h2 id="titulo-recomendados" className="font-semibold">
          Portales recomendados
        </h2>
        <p className="text-tenue max-w-prose text-sm leading-relaxed">
          La IA busca en internet qué portales, generales y especializados, se usan para {puestos.join(', ') || 'tus puestos'} en{' '}
          {ubicaciones.join(', ') || 'tus ubicaciones'}, y comprueba si puede leer sus ofertas.
        </p>
        <button
          disabled={tareaActiva(escaneo)}
          onClick={onRecomendar}
          className={`boton ${escaneo?.resultado && !escaneoAntiguo(escaneo.resultado, prefs) ? '' : 'boton-acento'}`}
        >
          {escaneo?.resultado ? 'Volver a recomendar' : 'Recomendar portales'}
        </button>
        {escaneo && <EstadoTarea tarea={escaneo} texto="Buscando portales" />}

        {escaneo?.resultado && (
          <>
            {escaneoAntiguo(escaneo.resultado, prefs) && !tareaActiva(escaneo) && (
              <p className="text-acento max-w-prose text-sm">
                Estas recomendaciones son para {escaneo.resultado.busca.puestos.join(', ')} en{' '}
                {escaneo.resultado.busca.ubicaciones.join(', ')}. Has cambiado la búsqueda desde entonces.
              </p>
            )}
            <p className="max-w-prose text-sm leading-relaxed">{escaneo.resultado.resumen}</p>
            <ul className="divide-linea border-linea divide-y border-t">
              {escaneo.resultado.portales.map((p) => (
                <li key={p.dominio} className="flex flex-wrap items-start justify-between gap-x-6 gap-y-3 py-4 text-sm">
                  <div className="min-w-0 max-w-prose flex-1 basis-72 space-y-1">
                    <h3 className="font-medium">{p.nombre}</h3>
                    <p className="text-tenue flex flex-wrap gap-x-4">
                      <a
                        href={`https://${p.dominio}`}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="hover:text-acento underline underline-offset-4"
                      >
                        {p.dominio}
                      </a>
                      <span>{p.pais}</span>
                      <span>{p.especializado ? 'Especializado' : 'General'}</span>
                    </p>
                    <p className="leading-relaxed">{p.motivo}</p>
                    <p className="text-tenue leading-relaxed">{ACCESO[p.acceso]}</p>
                  </div>
                  {tiene(p.dominio) ? (
                    <p className="text-acento py-1.5">Añadido</p>
                  ) : (
                    <button
                      disabled={guardando || lleno}
                      onClick={() => guardar([...portales, { nombre: p.nombre, dominio: p.dominio }])}
                      aria-label={`Añadir ${p.nombre}`}
                      className="boton"
                    >
                      Añadir
                    </button>
                  )}
                </li>
              ))}
            </ul>
          </>
        )}
      </section>
    </div>
  )
}
