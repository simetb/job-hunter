import { useState } from 'react'
import { MODELOS, PROVEEDORES, RECOMENDADOS, USOS, type Modelos, type Proveedor, type Uso } from '../types'

interface Props {
  proveedor: Proveedor
  modelos: Modelos
  onChange: (modelos: Modelos) => void
}

export function SelectorModelos({ proveedor, modelos, onChange }: Props) {
  // Las propuestas usan siempre Claude, aunque se busque con otra IA.
  const filas: [Proveedor, Uso][] = [
    [proveedor, 'busqueda'],
    [proveedor, 'analisis'],
    [proveedor, 'cv'],
    ['claude', 'propuesta'],
  ]
  const cambiados = filas.some(
    ([cli, uso]) => (modelos[cli] as Record<Uso, string>)[uso] !== (RECOMENDADOS[cli] as Record<Uso, string>)[uso],
  )
  return (
    <details className="group">
      <summary className="hover:text-acento flex list-none items-center gap-2 text-sm font-medium [&::-webkit-details-marker]:hidden">
        <svg
          aria-hidden
          viewBox="0 0 12 12"
          className="size-3 shrink-0 transition-transform group-open:rotate-90"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.75"
          strokeLinecap="round"
          strokeLinejoin="round"
        >
          <path d="M4 2l4 4-4 4" />
        </svg>
        Modelo para cada tarea
        <span className="text-tenue ml-auto font-normal">{cambiados ? 'Personalizados' : proveedor === 'api' ? 'El de la conexión' : 'Recomendados'}</span>
      </summary>
      <div className="mt-3 space-y-3">
        {filas.map(([cli, uso]) => (
          <Fila
            key={`${cli}-${uso}`}
            cli={cli}
            etiqueta={cli === proveedor ? USOS[uso] : `${USOS[uso]} (${PROVEEDORES[cli]})`}
            valor={(modelos[cli] as Record<Uso, string>)[uso]}
            recomendado={(RECOMENDADOS[cli] as Record<Uso, string>)[uso]}
            onChange={(valor) => onChange({ ...modelos, [cli]: { ...modelos[cli], [uso]: valor } })}
          />
        ))}
      </div>
    </details>
  )
}

interface PropsFila {
  cli: Proveedor
  etiqueta: string
  valor: string
  recomendado: string
  onChange: (valor: string) => void
}

function Fila({ cli, etiqueta, valor, recomendado, onChange }: PropsFila) {
  const opciones = MODELOS[cli]
  const [otro, setOtro] = useState(valor !== '' && !(valor in opciones))

  return (
    <div>
      <label>
        <span className="text-tenue mb-1 block text-sm">{etiqueta}</span>
        <select
          value={otro ? 'otro' : valor}
          onChange={(e) => {
            const elegido = e.target.value
            setOtro(elegido === 'otro')
            onChange(elegido === 'otro' ? '' : elegido)
          }}
          className="campo"
        >
          {Object.entries(opciones).map(([id, nombre]) => (
            <option key={id} value={id}>
              {nombre}
              {id === recomendado && ' (recomendado)'}
            </option>
          ))}
          <option value="">{cli === 'api' ? 'El de la conexión' : `Predeterminado de ${PROVEEDORES[cli]}`}</option>
          <option value="otro">Otro modelo…</option>
        </select>
      </label>
      {otro && (
        <input
          required
          // Si el grupo está plegado, el navegador no podría mostrar el error.
          onInvalid={(e) => e.currentTarget.closest('details')?.setAttribute('open', '')}
          autoFocus={valor === ''}
          maxLength={120}
          pattern={cli === 'api' ? '[A-Za-z0-9@][A-Za-z0-9._:\\/@\\[\\]\\-]*' : '[A-Za-z0-9][A-Za-z0-9._\\[\\]\\-]*'}
          title="Nombre del modelo tal como lo acepta el servicio, sin espacios"
          aria-label={`Nombre del modelo para ${etiqueta.toLowerCase()}`}
          placeholder={{ claude: 'claude-opus-5', codex: 'gpt-6-sol', api: 'proveedor/modelo' }[cli]}
          value={valor}
          onChange={(e) => onChange(e.target.value.trim())}
          className="campo mt-2"
        />
      )}
    </div>
  )
}
