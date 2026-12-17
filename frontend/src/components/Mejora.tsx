import { useState } from 'react'
import { tareaActiva, type OfertaMejorada, type Respuesta, type Tarea, type TareaMejora } from '../types'
import { Formulario } from './Entrevista'
import { EstadoTarea } from './EstadoTarea'

const OBJETIVO = 'mejora:objetivo'

interface PropsFila {
  nombre: string
  valorada: OfertaMejorada | undefined
  objetivo: number
  /** Sin `onElegir`, no se puede elegir. */
  elegida: boolean
  onElegir?: (si: boolean) => void
}

function Fila({ nombre, valorada, objetivo, elegida, onElegir }: PropsFila) {
  const alcanzado = !!valorada && valorada.compatibilidad >= objetivo
  return (
    <li className="space-y-2 py-4">
      <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
        {onElegir ? (
          <label className="flex min-w-0 cursor-pointer items-baseline gap-3 font-medium">
            <input
              type="checkbox"
              checked={elegida}
              onChange={(e) => onElegir(e.target.checked)}
              className="size-4 shrink-0 translate-y-0.5"
            />
            <span className="min-w-0 break-words">{nombre}</span>
          </label>
        ) : (
          <p className="min-w-0 font-medium break-words">{nombre}</p>
        )}
        {valorada && (
          <p className="shrink-0 tabular-nums">
            <span className="text-tenue">{valorada.inicial}% → </span>
            <span className="text-acento font-semibold">{valorada.compatibilidad}%</span>
            <span className="text-tenue ml-3">
              {alcanzado ? 'Objetivo alcanzado' : `A ${objetivo - valorada.compatibilidad} puntos del objetivo`}
            </span>
          </p>
        )}
      </div>
      {valorada?.motivo && <p className="text-tenue leading-relaxed">{valorada.motivo}</p>}
      {valorada && valorada.pendientes.length > 0 && (
        <details>
          <summary className="hover:text-acento">Requisitos sin cubrir ({valorada.pendientes.length})</summary>
          <ul className="mt-2 space-y-2">
            {valorada.pendientes.map((p) => (
              <li key={p.requisito}>
                {p.requisito}
                <span className="text-tenue block leading-relaxed">{p.motivo}</span>
              </li>
            ))}
          </ul>
        </details>
      )}
    </li>
  )
}

interface Props {
  tarea: TareaMejora
  tareas: Tarea[]
  onResponder: (respuestas: Respuesta[]) => Promise<boolean>
  /** Guarda el perfil y crea un CV para cada una de las ofertas indicadas. */
  onTerminar: (ofertas: string[]) => Promise<boolean>
  onDescartar: () => void
}

/** Completa el perfil con preguntas sobre lo que piden una o varias ofertas. */
export function Mejora({ tarea, tareas, onResponder, onTerminar, onDescartar }: Props) {
  const [objetivo, setObjetivo] = useState(() => Number(localStorage.getItem(OBJETIVO)) || 85)
  const [excluidas, setExcluidas] = useState<ReadonlySet<string>>(new Set())
  const [guardando, setGuardando] = useState(false)

  const activa = tareaActiva(tarea)
  const { resultado, ofertas } = tarea
  const preguntas = resultado?.preguntas ?? []
  const varias = ofertas.length > 1
  const elegidas = ofertas.map((o) => o.oferta_id).filter((id) => !excluidas.has(id))
  const porAnalizar = tareas.filter(
    (t) => t.tipo === 'analisis' && tareaActiva(t) && ofertas.some((o) => o.oferta_id === t.oferta_id),
  ).length

  const terminar = async (ids: string[]) => {
    setGuardando(true)
    if (!(await onTerminar(ids))) setGuardando(false)
  }
  const crear = elegidas.length === 1 ? 'crear el CV' : `crear ${elegidas.length} CV`

  return (
    <section aria-labelledby="titulo-mejora" className="space-y-8 text-sm">
      <div className="max-w-prose space-y-2">
        <h2 id="titulo-mejora" className="text-base font-semibold">
          Maximizar la compatibilidad
        </h2>
        <p className="text-tenue leading-relaxed">
          La IA pregunta por la experiencia que {varias ? 'piden las ofertas' : 'pide la oferta'} y que tu perfil no
          recoge. Responde solo con experiencia real: tendrás que explicarla en una entrevista.
        </p>
      </div>

      <div>
        <label className="flex flex-wrap items-center gap-3">
          Compatibilidad objetivo
          <input
            type="range"
            min={50}
            max={100}
            step={5}
            value={objetivo}
            onChange={(e) => {
              setObjetivo(e.target.valueAsNumber)
              localStorage.setItem(OBJETIVO, e.target.value)
            }}
            className="w-40"
          />
          <span className="w-10 tabular-nums">{objetivo}%</span>
        </label>
        <ul className="divide-linea border-linea mt-3 divide-y border-y">
          {ofertas.map(({ oferta_id: id, oferta }) => (
            <Fila
              key={id}
              nombre={`${oferta.puesto}, ${oferta.empresa}`}
              valorada={resultado?.ofertas.find((o) => o.oferta_id === id)}
              objetivo={objetivo}
              elegida={!excluidas.has(id)}
              onElegir={
                varias && resultado && !activa
                  ? (si) =>
                      setExcluidas((actual) => {
                        const nuevas = new Set(actual)
                        if (si) nuevas.delete(id)
                        else nuevas.add(id)
                        return nuevas
                      })
                  : undefined
              }
            />
          ))}
        </ul>
      </div>

      {porAnalizar > 0 && tarea.estado === 'pendiente' ? (
        <p role="status" className="text-acento">
          {porAnalizar === 1 ? 'Analizando antes los requisitos de 1 oferta…' : `Analizando antes los requisitos de ${porAnalizar} ofertas…`}
        </p>
      ) : (
        <EstadoTarea tarea={tarea} texto="Comparando tu perfil con los requisitos" />
      )}
      {tarea.estado === 'error' && (
        <button onClick={() => onResponder([])} className="boton">
          Reintentar
        </button>
      )}

      {tarea.estado === 'completada' && preguntas.length > 0 && (
        <Formulario key={tarea.creada} ronda={tarea.creada} preguntas={preguntas} onEnviar={onResponder} />
      )}

      {resultado && !activa && (
        <div className="border-linea space-y-4 border-t pt-6">
          <h3 className="font-medium">Cambios en tu perfil</h3>
          {resultado.cambios.length > 0 ? (
            <ul className="max-w-prose list-disc space-y-1 pl-5 leading-relaxed">
              {resultado.cambios.map((c) => (
                <li key={c}>{c}</li>
              ))}
            </ul>
          ) : (
            <p className="text-tenue">Todavía no hay cambios.</p>
          )}
          <details>
            <summary className="hover:text-acento">Ver el perfil completo</summary>
            <pre
              tabIndex={0}
              className="bg-panel mt-3 max-h-96 overflow-y-auto rounded-md p-4 font-mono text-xs leading-relaxed break-words whitespace-pre-wrap"
            >
              {resultado.perfil}
            </pre>
          </details>
          <p className="text-tenue max-w-prose leading-relaxed">
            {preguntas.length > 0
              ? 'Puedes terminar ahora o responder antes a las preguntas pendientes. '
              : 'No hay más preguntas: este es el máximo alcanzable con tu experiencia. '}
            {tarea.aplicar &&
              (tarea.aprobar
                ? 'Cada CV esperará tu aprobación en «Propuestas aplicadas». '
                : 'Las propuestas se prepararán sin esperar tu aprobación. ')}
            Se conserva una copia del perfil anterior en la carpeta de datos (profile.anterior.md).
          </p>
          <div className="flex flex-wrap items-center gap-3">
            <button
              disabled={guardando || !elegidas.length}
              onClick={() => terminar(elegidas)}
              className="boton boton-acento"
            >
              {tarea.aplicar ? `Guardar el perfil, ${crear} y aplicar` : `Guardar el perfil y ${crear}`}
            </button>
            <button disabled={guardando} onClick={() => terminar([])} className="boton">
              Guardar solo el perfil
            </button>
          </div>
        </div>
      )}

      {tarea.estado !== 'en_curso' && (
        <button onClick={onDescartar} className="text-tenue hover:text-fallo underline underline-offset-4">
          {activa ? 'Cancelar' : 'Descartar sin guardar'}
        </button>
      )}
    </section>
  )
}
