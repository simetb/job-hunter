import type { Cv } from '../types'

interface Props {
  cvs: Cv[]
  valor: string
  onChange: (id: string) => void
}

export function SelectorCv({ cvs, valor, onChange }: Props) {
  return (
    <label className="flex min-w-0 items-center gap-2 text-sm">
      CV
      <select
        value={valor}
        onChange={(e) => onChange(e.target.value)}
        className="campo !w-auto max-w-64 min-w-0 !py-1.5"
      >
        {cvs.map((cv) => (
          <option key={cv.id} value={cv.id}>
            {cv.nombre}
            {cv.generado ? ' (creado con IA)' : ''}
          </option>
        ))}
      </select>
    </label>
  )
}
