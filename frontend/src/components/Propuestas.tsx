import { useState } from 'react'
import { urlCv } from '../api'
import { enPreparacion, ESTADOS_PROPUESTA, type Cv, type EstadoManual, type ParejaCv, type Propuesta } from '../types'
import { ComoAplicar } from './ComoAplicar'
import { SelectorCv } from './SelectorCv'
import { formatearSalario } from './TarjetaOferta'

interface Props {
  propuestas: Propuesta[]
  cvs: Cv[]
  moneda: string
  onPreparar: (id: string, cv: string) => void
  onCambiar: (id: string, estado: EstadoManual) => void
  onAprobar: (aprobadas: ParejaCv[]) => void
  onQuitarDeLaCola: (id: string) => void
}

const ETAPAS = ['lista', 'enviada', 'entrevista', 'oferta'] as const
const NOMBRE_ETAPA = { lista: 'Preparada', enviada: 'Enviada', entrevista: 'Entrevista', oferta: 'Oferta' }
const MANUALES: EstadoManual[] = ['enviada', 'entrevista', 'oferta', 'rechazada']

const fechaCorta = (fecha: string) =>
  new Date(fecha).toLocaleDateString('es-ES', { day: 'numeric', month: 'short' })

/** Etapa más avanzada; una propuesta rechazada conserva la que alcanzó. */
function etapaAlcanzada({ estado, historial }: Propuesta) {
  if (estado !== 'rechazada') return ETAPAS.indexOf(estado as (typeof ETAPAS)[number])
  const anterior = historial.findLast((h) => h.estado !== 'rechazada')?.estado
  return Math.max(1, ETAPAS.indexOf(anterior as (typeof ETAPAS)[number]))
}

function Etapas({ propuesta }: { propuesta: Propuesta }) {
  const alcanzada = etapaAlcanzada(propuesta)
  return (
    <ol aria-label="Progreso" className="grid grid-cols-4 gap-2">
      {ETAPAS.map((etapa, i) => {
        const fecha = propuesta.historial.findLast((h) => h.estado === etapa)?.fecha
        const hecha = i <= alcanzada
        return (
          <li key={etapa} aria-current={i === alcanzada ? 'step' : undefined} className="text-xs">
            <div className={`mb-1.5 h-1 rounded-full ${hecha ? 'bg-acento' : 'bg-linea'}`} />
            <p className={hecha ? '' : 'text-tenue'}>{NOMBRE_ETAPA[etapa]}</p>
            {hecha && fecha && <p className="text-tenue">{fechaCorta(fecha)}</p>}
          </li>
        )
      })}
    </ol>
  )
}

function Fila({ propuesta, cvs, moneda, onPreparar, onCambiar, onAprobar, onQuitarDeLaCola }: { propuesta: Propuesta } & Omit<Props, 'propuestas'>) {
  const { id, oferta, estado, error, resumen, pendientes, logs } = propuesta
  const [elegido, setElegido] = useState<string | null>(null)
  const cv =
    cvs.find((c) => c.id === elegido) ?? cvs.find((c) => c.id === propuesta.cv?.id) ?? cvs.find((c) => c.principal)
  const manual = MANUALES.includes(estado as EstadoManual)
  const ocupada = enPreparacion(propuesta)
  const porAprobar = estado === 'por_aprobar'
  const esPublicacion = oferta.tipo === 'publicacion'
  const fallo = estado === 'error' || estado === 'rechazada'

  return (
    <li className="space-y-4 py-6">
      <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-2">
        <div className="min-w-0">
          <h3 className="font-semibold text-pretty">{oferta.puesto}</h3>
          <p className="text-sm">
            {oferta.empresa}
            <span className="text-tenue ml-4">{formatearSalario(oferta, moneda)}</span>
          </p>
          {propuesta.cv && <p className="text-tenue text-sm break-words">CV: {propuesta.cv.nombre}</p>}
        </div>
        <p role="status" className={`text-sm font-medium ${fallo ? 'text-fallo' : 'text-acento'}`}>
          {ESTADOS_PROPUESTA[estado]}
        </p>
      </div>

      <Etapas propuesta={propuesta} />

      {error && <p className="text-fallo max-w-prose text-sm break-words">{error}</p>}
      {estado === 'preparando' && logs.at(-1)?.startsWith('[elegir]') && (
        <p role="alert" className="border-acento max-w-prose rounded-lg border p-4 text-sm leading-relaxed">
          Tu cuenta tiene varios Chrome conectados. Pulsa «Conectar» en el que quieras utilizar: la pregunta aparece en
          cada uno y espera dos minutos. Tu elección se recordará y puedes cambiarla en «Ajustes».
        </p>
      )}
      {!manual && resumen && <p className="max-w-prose text-sm leading-relaxed">{resumen}</p>}
      {!manual && esPublicacion && <ComoAplicar texto={oferta.como_aplicar} />}
      {!manual && !esPublicacion && pendientes.length > 0 && (
        <div className="max-w-prose text-sm leading-relaxed">
          <p className="font-medium">Datos pendientes de completar:</p>
          <ul className="text-tenue list-disc pl-5">
            {pendientes.map((p) => (
              <li key={p}>{p}</li>
            ))}
          </ul>
        </div>
      )}
      {porAprobar && cv && (
        <div className="border-acento max-w-prose space-y-3 rounded-lg border p-4 text-sm">
          <p className="font-medium">La IA ha creado un CV para esta oferta. Revísalo antes de continuar.</p>
          {cv.avisos.length > 0 && (
            <ul className="text-tenue list-disc space-y-1 pl-5 leading-relaxed">
              {cv.avisos.map((a) => (
                <li key={a}>{a}</li>
              ))}
            </ul>
          )}
          <SelectorCv cvs={cvs} valor={cv.id} onChange={setElegido} />
          <div className="flex flex-wrap items-center gap-2">
            <a href={urlCv(cv.id)} target="_blank" rel="noopener" className="boton">
              Ver CV
            </a>
            <button onClick={() => onAprobar([{ oferta_id: id, cv_id: cv.id }])} className="boton boton-acento">
              Aprobar y continuar
            </button>
            <button
              onClick={() => onQuitarDeLaCola(id)}
              className="text-tenue hover:text-fallo px-2 underline underline-offset-4"
            >
              Descartar propuesta
            </button>
          </div>
        </div>
      )}
      {estado === 'lista' && (
        <p className="text-tenue text-sm">
          {esPublicacion
            ? 'Envía tu CV por el medio indicado y marca la propuesta como enviada.'
            : 'Revisa la solicitud en Chrome, envíala y márcala aquí como enviada.'}
        </p>
      )}

      <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-sm">
        {!ocupada && !porAprobar && (
          <label className="flex items-center gap-2">
            Progreso
            <select
              value={manual ? estado : ''}
              onChange={(e) => onCambiar(id, e.target.value as EstadoManual)}
              className="campo !w-auto !py-1.5"
            >
              {!manual && <option value="">Sin enviar</option>}
              {MANUALES.map((m) => (
                <option key={m} value={m}>
                  {ESTADOS_PROPUESTA[m]}
                </option>
              ))}
            </select>
          </label>
        )}
        {(estado === 'pendiente' || estado === 'creando_cv') && (
          <button
            onClick={() => onQuitarDeLaCola(id)}
            aria-label={`Quitar de la cola ${oferta.puesto}`}
            className="text-tenue hover:text-texto underline underline-offset-4"
          >
            Quitar de la cola
          </button>
        )}
        {!ocupada && !porAprobar && !manual && cv && (
          <>
            {esPublicacion && (
              <a href={urlCv(cv.id)} target="_blank" rel="noopener" className="boton">
                Ver CV
              </a>
            )}
            <SelectorCv cvs={cvs} valor={cv.id} onChange={setElegido} />
            <button
              onClick={() => onPreparar(id, cv.id)}
              className="text-tenue hover:text-texto underline underline-offset-4"
            >
              {esPublicacion ? 'Cambiar CV' : 'Preparar de nuevo'}
            </button>
          </>
        )}
        <a
          href={oferta.url}
          target="_blank"
          rel="noopener noreferrer"
          className="text-acento underline-offset-4 hover:underline"
        >
          {esPublicacion ? 'Ver publicación en' : 'Ver en'} {oferta.portal}
        </a>
      </div>

      {logs.length > 0 && !manual && (
        <details open={ocupada}>
          <summary className="text-tenue hover:text-texto text-sm">Registro ({logs.length})</summary>
          <pre
            tabIndex={0}
            className="text-tenue bg-panel mt-2 max-h-56 overflow-y-auto rounded-md p-4 font-mono text-xs leading-relaxed break-words whitespace-pre-wrap"
          >
            {logs.join('\n')}
          </pre>
        </details>
      )}
    </li>
  )
}

export function Propuestas({ propuestas, ...resto }: Props) {
  if (!propuestas.length) {
    return (
      <p className="text-tenue max-w-prose text-sm leading-relaxed">
        Todavía no hay propuestas. Selecciona una o varias ofertas en «Resultados»: Claude abrirá cada solicitud en
        tu Chrome, adjuntará el CV y se detendrá antes de enviarla.
      </p>
    )
  }

  const cuenta = (...estados: string[]) => propuestas.filter((p) => estados.includes(p.estado)).length
  const resumen = [
    ['Sin enviar', cuenta('creando_cv', 'por_aprobar', 'pendiente', 'preparando', 'requiere_accion', 'lista', 'error')],
    ['Enviadas', cuenta('enviada')],
    ['En entrevista', cuenta('entrevista')],
    ['Con oferta', cuenta('oferta')],
    ['Rechazadas', cuenta('rechazada')],
  ] as const

  const porAprobar = propuestas.filter((p) => p.estado === 'por_aprobar')

  return (
    <section aria-label="Propuestas aplicadas">
      <dl className="border-linea flex flex-wrap gap-x-8 gap-y-3 border-b pb-5 text-sm">
        {resumen.map(([nombre, total]) => (
          <div key={nombre} className="flex items-baseline gap-2">
            <dt className="text-tenue">{nombre}</dt>
            <dd className="font-semibold tabular-nums">{total}</dd>
          </div>
        ))}
      </dl>
      {porAprobar.length > 1 && (
        <div className="border-linea flex flex-wrap items-center justify-between gap-x-6 gap-y-3 border-b py-4 text-sm">
          <p>Hay {porAprobar.length} CV esperando tu aprobación.</p>
          <button
            onClick={() => resto.onAprobar(porAprobar.map((p) => ({ oferta_id: p.id })))}
            className="boton boton-acento"
          >
            Aprobar los {porAprobar.length}
          </button>
        </div>
      )}
      <ul className="divide-linea divide-y">
        {propuestas.map((p) => (
          <Fila key={p.id} propuesta={p} {...resto} />
        ))}
      </ul>
    </section>
  )
}
