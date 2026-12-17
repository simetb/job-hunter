import { useId, useState } from 'react'

interface Props {
  etiqueta: string
  valores: string[]
  onChange: (valores: string[]) => void
  ejemplo: string
}

/** Lista editable: Intro o coma añaden; el aspa quita. */
export function ListaTexto({ etiqueta, valores, onChange, ejemplo }: Props) {
  const id = useId()
  const [texto, setTexto] = useState('')

  const anadir = () => {
    const nuevos = texto
      .split(',')
      .map((v) => v.trim())
      .filter(Boolean)
    if (nuevos.length) onChange([...new Set([...valores, ...nuevos])])
    setTexto('')
  }

  return (
    <div>
      <label htmlFor={id} className="etiqueta">
        {etiqueta}
      </label>
      <div className="campo focus-within:border-acento flex flex-wrap gap-1.5 !p-1.5">
        {valores.map((valor) => (
          <span key={valor} className="bg-linea flex max-w-full items-center rounded pl-2 text-sm">
            <span className="truncate">{valor}</span>
            <button
              type="button"
              aria-label={`Quitar ${valor}`}
              onClick={() => onChange(valores.filter((v) => v !== valor))}
              className="text-tenue hover:text-texto px-2 py-1"
            >
              ×
            </button>
          </span>
        ))}
        <input
          id={id}
          value={texto}
          maxLength={100}
          placeholder={valores.length ? 'Añadir…' : ejemplo}
          onChange={(e) => setTexto(e.target.value)}
          onBlur={anadir}
          onKeyDown={(e) => {
            if (e.key === 'Enter' || e.key === ',') {
              e.preventDefault()
              anadir()
            } else if (e.key === 'Backspace' && !texto) {
              onChange(valores.slice(0, -1))
            }
          }}
          className="placeholder:text-tenue min-w-24 flex-1 bg-transparent px-1.5 py-1 text-sm outline-none"
        />
      </div>
    </div>
  )
}
