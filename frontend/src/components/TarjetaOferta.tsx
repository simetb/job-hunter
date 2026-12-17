import {
  COMPATIBILIDAD_BAJA,
  ESTADOS_PROPUESTA,
  MODALIDADES,
  tareaActiva,
  type Cv,
  type NuevaTarea,
  type Oferta,
  type Propuesta,
  type Tarea,
} from '../types'
import { AnalisisOferta } from './AnalisisOferta'
import { ComoAplicar } from './ComoAplicar'
import { EstadoTarea } from './EstadoTarea'
import { SelectorCv } from './SelectorCv'

export function formatearSalario({ salario_minimo: min, salario_maximo: max }: Oferta, moneda: string) {
  const importe = (n: number) =>
    n.toLocaleString('es-ES', { style: 'currency', currency: moneda, maximumFractionDigits: 0 })
  if (min !== null && max !== null) return min === max ? importe(min) : `${importe(min)} a ${importe(max)}`
  if (min !== null) return `Desde ${importe(min)}`
  if (max !== null) return `Hasta ${importe(max)}`
  return 'Salario no publicado'
}

function formatearFecha(fecha: string | null) {
  if (!fecha) return 'Fecha sin confirmar'
  const [a, m, d] = fecha.split('-').map(Number)
  return `Publicada el ${new Date(a, m - 1, d).toLocaleDateString('es-ES', { day: 'numeric', month: 'long' })}`
}

interface Props {
  oferta: Oferta
  moneda: string
  propuesta: Propuesta | undefined
  /** El CV con el que se aplicaría. */
  cv: Cv | undefined
  /** Sin `onSeleccionar`, la tarjeta no se puede elegir. */
  seleccionada?: boolean
  cvs: Cv[]
  /** Solo las de esta oferta. */
  tareas: Tarea[]
  tienePerfil: boolean
  onElegirCv: (id: string) => void
  onSeleccionar?: (seleccionada: boolean) => void
  onPreparar: (cv: string) => void
  /** Lleva a subir lo que falta, con el motivo. */
  onFaltaDocumento: (motivo: string) => void
  onTarea: (tarea: NuevaTarea) => void
  onMejorar: () => void
  onVerPropuestas: () => void
}

export function TarjetaOferta({
  oferta,
  moneda,
  propuesta,
  cv,
  seleccionada,
  cvs,
  tareas,
  tienePerfil,
  onElegirCv,
  onSeleccionar,
  onPreparar,
  onFaltaDocumento,
  onTarea,
  onMejorar,
  onVerPropuestas,
}: Props) {
  const id = oferta.clave
  const esPublicacion = oferta.tipo === 'publicacion'
  const analisis = tareas.find((t) => t.tipo === 'analisis')
  const generacion = tareas.find((t) => t.tipo === 'cv')

  // La referencia es el perfil; sin él, el CV que mejor encaja.
  const analizada = analisis?.resultado?.compatibilidad_perfil ?? analisis?.resultado?.cvs[0]?.compatibilidad
  const baja = Math.min(oferta.compatibilidad, analizada ?? 100) < COMPATIBILIDAD_BAJA
  const accionAnalisis = analisis?.resultado
    ? 'Repetir análisis'
    : baja
      ? 'Analizar requisitos no cubiertos'
      : 'Comparar con mi perfil'
  return (
    <li className="grid gap-x-6 gap-y-3 py-6 sm:grid-cols-[4.5rem_1fr]">
      <div>
        <p className="text-acento text-2xl font-semibold tabular-nums">{oferta.compatibilidad}%</p>
        <p className="sr-only">de compatibilidad</p>
        <div aria-hidden className="bg-linea mt-1.5 h-1 w-16 rounded-full">
          <div className="bg-acento h-full rounded-full" style={{ width: `${oferta.compatibilidad}%` }} />
        </div>
        {!propuesta && onSeleccionar && (
          <label className="mt-3 flex w-fit cursor-pointer items-center gap-2 py-1 text-sm">
            <input
              type="checkbox"
              checked={!!seleccionada}
              onChange={(e) => onSeleccionar(e.target.checked)}
              aria-label={`Elegir ${oferta.puesto}, ${oferta.empresa}`}
              className="size-4"
            />
            Elegir
          </label>
        )}
      </div>

      <div className="min-w-0 space-y-3">
        <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-2">
          <div className="min-w-0">
            <h3 className="font-semibold text-pretty">{oferta.puesto}</h3>
            <p className="text-sm">{oferta.empresa}</p>
          </div>
          <a
            href={oferta.url}
            target="_blank"
            rel="noopener noreferrer"
            className="text-acento shrink-0 text-sm font-medium underline-offset-4 hover:underline"
          >
            {esPublicacion ? 'Ver publicación en' : 'Ver en'} {oferta.portal}
          </a>
        </div>

        <ul className="text-tenue flex flex-wrap gap-x-5 gap-y-1 text-sm">
          <li className="text-texto tabular-nums">{formatearSalario(oferta, moneda)}</li>
          {esPublicacion && <li className="text-acento">Publicación</li>}
          <li>{oferta.ubicacion}</li>
          <li>{oferta.modalidad ? MODALIDADES[oferta.modalidad] : 'Modalidad no indicada'}</li>
          <li>{formatearFecha(oferta.fecha_publicacion)}</li>
        </ul>

        {oferta.motivo_compatibilidad && (
          <p className="max-w-prose text-sm leading-relaxed text-pretty">{oferta.motivo_compatibilidad}</p>
        )}

        {oferta.requisitos_faltantes.length > 0 && (
          <p className="text-tenue max-w-prose text-sm leading-relaxed">
            Requisitos no cubiertos: {oferta.requisitos_faltantes.join('; ')}
          </p>
        )}

        {oferta.tecnologias.length > 0 && (
          <ul aria-label="Habilidades y herramientas" className="flex flex-wrap gap-1.5">
            {oferta.tecnologias.map((t) => (
              <li key={t} className="bg-campo rounded px-2 py-0.5 text-xs">
                {t}
              </li>
            ))}
          </ul>
        )}

        {esPublicacion && <ComoAplicar texto={oferta.como_aplicar} />}

        {analisis?.resultado && <AnalisisOferta analisis={analisis.resultado} baja={baja} />}

        <div className="flex flex-wrap items-center gap-2 pt-1 text-sm">
          <button
            onClick={() =>
              tienePerfil || cvs.length
                ? onTarea({ tipo: 'analisis', oferta_id: id })
                : onFaltaDocumento('Para analizar los requisitos de una oferta, completa antes tu perfil profesional.')
            }
            disabled={tareaActiva(analisis)}
            className={`boton ${baja && !analisis?.resultado ? 'boton-acento' : ''}`}
          >
            {accionAnalisis}
          </button>
          <button
            onClick={() =>
              tienePerfil
                ? onTarea({ tipo: 'cv', oferta_id: id })
                : onFaltaDocumento('Para crear un CV adaptado a una oferta, completa antes tu perfil profesional.')
            }
            disabled={tareaActiva(generacion)}
            className="boton"
          >
            {cvs.some((c) => c.oferta === id) ? 'Crear otro CV para esta oferta' : 'Crear CV para esta oferta'}
          </button>
          <button
            onClick={() =>
              tienePerfil
                ? onMejorar()
                : onFaltaDocumento('Para maximizar la compatibilidad, completa antes tu perfil profesional.')
            }
            className="boton"
          >
            Maximizar compatibilidad
          </button>
        </div>
        {analisis && <EstadoTarea tarea={analisis} texto="Analizando la oferta" />}
        {generacion && <EstadoTarea tarea={generacion} texto="Creando el CV" />}

        <div className="flex flex-wrap items-center gap-x-3 gap-y-2 text-sm">
          {propuesta ? (
            <button onClick={onVerPropuestas} className="hover:text-acento underline underline-offset-4">
              Propuesta: {ESTADOS_PROPUESTA[propuesta.estado].toLowerCase()}
            </button>
          ) : cv ? (
            <>
              <SelectorCv cvs={cvs} valor={cv.id} onChange={onElegirCv} />
              <button onClick={() => onPreparar(cv.id)} className="boton">
                Aplicar con este CV
              </button>
              <span className="text-tenue">
                {esPublicacion
                  ? 'Se registra la propuesta; el envío lo realizas tú por el medio indicado.'
                  : `Claude lo adjunta en ${oferta.portal}; la revisión y el envío los realizas tú.`}
              </span>
            </>
          ) : (
            <button onClick={() => onFaltaDocumento('Para aplicar a una oferta, sube antes tu CV.')} className="boton">
              Aplicar
            </button>
          )}
        </div>
      </div>
    </li>
  )
}
