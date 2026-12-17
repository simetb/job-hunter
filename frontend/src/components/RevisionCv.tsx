import type { Revision } from '../types'

function Lista({ titulo, pares }: { titulo: string; pares: [string, string][] }) {
  if (!pares.length) return null
  return (
    <div>
      <h4 className="font-medium">{titulo}</h4>
      <ul className="divide-linea mt-1 divide-y">
        {pares.map(([que, como]) => (
          <li key={que} className="space-y-1 py-2.5 leading-relaxed">
            <p className="text-tenue">{que}</p>
            <p>{como}</p>
          </li>
        ))}
      </ul>
    </div>
  )
}

export function RevisionCv({ revision }: { revision: Revision }) {
  const { resumen, cobertura, omisiones, mejoras, discrepancias } = revision
  return (
    <div className="bg-panel border-linea max-w-prose space-y-4 rounded-lg border p-4 text-sm">
      {cobertura === null ? (
        <p className="text-tenue">Añade tu perfil y repite la revisión para saber qué experiencia falta en este CV.</p>
      ) : (
        <p>
          Expresa el <span className="text-acento font-semibold tabular-nums">{cobertura}%</span> de la experiencia
          relevante de tu perfil.
        </p>
      )}
      <p className="leading-relaxed">{resumen}</p>
      <Lista titulo="Experiencia no reflejada" pares={omisiones.map((o) => [o.experiencia, o.sugerencia])} />
      <Lista titulo="Mejoras" pares={mejoras.map((m) => [m.problema, m.propuesta])} />
      {discrepancias.length > 0 && (
        <div>
          <h4 className="font-medium">No coincide con tu perfil</h4>
          <ul className="mt-1 list-disc space-y-1 pl-5 leading-relaxed">
            {discrepancias.map((d) => (
              <li key={d}>{d}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}
