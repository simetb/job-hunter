import type { Analisis } from '../types'

const ESTADOS = {
  cumple: 'Cumplido',
  en_perfil: 'No reflejado en el CV',
  parcial: 'Cumplido en parte',
  falta: 'No cubierto',
} as const

type Requisito = Analisis['requisitos'][number]

function Requisitos({ titulo, lista }: { titulo: string; lista: Requisito[] }) {
  if (!lista.length) return null
  return (
    <div>
      <h4 className="font-medium">{titulo}</h4>
      <ul className="divide-linea mt-1 divide-y">
        {lista.map((r) => (
          <li key={r.requisito} className="space-y-1 py-3">
            <div className="flex flex-wrap items-baseline justify-between gap-x-4">
              <p className="font-medium">{r.requisito}</p>
              <p className={`text-xs ${r.estado === 'falta' ? 'text-fallo' : 'text-acento'}`}>
                {ESTADOS[r.estado]}
                <span className="text-tenue">
                  , {r.obligatorio ? 'obligatorio' : 'valorable'}, impacto {r.impacto}
                </span>
              </p>
            </div>
            <p className="text-tenue leading-relaxed">{r.detalle}</p>
            {r.mejora && <p className="leading-relaxed">{r.mejora}</p>}
          </li>
        ))}
      </ul>
    </div>
  )
}

function Porcentaje({ nombre, valor, motivo }: { nombre: string; valor: number; motivo?: string }) {
  return (
    <li className="grid grid-cols-[3rem_1fr] gap-x-2">
      <span className="text-acento font-semibold tabular-nums">{valor}%</span>
      <span className="min-w-0 break-words">
        {nombre}
        {motivo && <span className="text-tenue block leading-relaxed">{motivo}</span>}
      </span>
    </li>
  )
}

/** `baja`: con poca compatibilidad, lo que falta se muestra desplegado. */
export function AnalisisOferta({ analisis, baja }: { analisis: Analisis; baja: boolean }) {
  const { resumen, cvs, compatibilidad_perfil: perfil, requisitos, oferta_completa } = analisis
  const cumplidos = requisitos.filter((r) => r.estado === 'cumple')
  const contar = requisitos.filter((r) => r.estado === 'en_perfil')
  const faltan = requisitos.filter((r) => r.estado === 'parcial' || r.estado === 'falta')

  return (
    <div className="bg-panel border-linea max-w-prose space-y-4 rounded-lg border p-4 text-sm">
      <div>
        <h4 className="font-medium">{perfil === null ? 'Comparación con tu CV' : 'Comparación con tu perfil'}</h4>
        <p className="mt-1 leading-relaxed">{resumen}</p>
      </div>
      {!oferta_completa && (
        <p className="text-tenue">
          El portal no dejó leer la oferta completa. El análisis usa solo los datos de la búsqueda y puede omitir
          requisitos.
        </p>
      )}
      {perfil === null && (
        <p className="text-tenue">
          Todavía no tienes perfil profesional. Complétalo y repite el análisis para que cuente toda tu experiencia.
        </p>
      )}
      <ul className="space-y-2">
        {perfil !== null && <Porcentaje nombre="Con tu perfil" valor={perfil} />}
        {cvs.map((c) => (
          <Porcentaje key={c.cv_id} nombre={perfil === null ? c.nombre : `Según «${c.nombre}»`} valor={c.compatibilidad} motivo={c.motivo} />
        ))}
      </ul>
      <details open={baja}>
        <summary className="hover:text-acento">
          Cómo mejorar la compatibilidad ({contar.length + faltan.length})
        </summary>
        <div className="mt-3 space-y-4">
          <Requisitos titulo="Experiencia no reflejada en tu CV" lista={contar} />
          <Requisitos titulo="Requisitos por cubrir" lista={faltan} />
          {!contar.length && !faltan.length && <p className="text-tenue">Cubres todos los requisitos.</p>}
        </div>
      </details>
      {cumplidos.length > 0 && (
        <details>
          <summary className="hover:text-acento">Requisitos cumplidos ({cumplidos.length})</summary>
          <ul className="mt-2 space-y-2">
            {cumplidos.map((r) => (
              <li key={r.requisito}>
                {r.requisito}
                <span className="text-tenue block leading-relaxed">{r.detalle}</span>
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  )
}
