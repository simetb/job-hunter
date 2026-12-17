interface Props<T extends string> {
  etiqueta: string
  opciones: Record<T, string>
  valores: T[]
  onChange: (valores: T[]) => void
  /** Solo una opción a la vez. */
  unica?: boolean
}

export function Opciones<T extends string>({ etiqueta, opciones, valores, onChange, unica }: Props<T>) {
  return (
    <fieldset>
      <legend className="etiqueta">{etiqueta}</legend>
      <div className="flex flex-wrap gap-2">
        {(Object.keys(opciones) as T[]).map((valor) => {
          const marcada = valores.includes(valor)
          return (
            <label
              key={valor}
              className="border-linea text-tenue hover:text-texto has-checked:border-acento has-checked:text-texto has-focus-visible:outline-acento cursor-pointer rounded-md border px-3 py-1.5 text-sm has-focus-visible:outline-2 has-focus-visible:outline-offset-2"
            >
              <input
                type={unica ? 'radio' : 'checkbox'}
                name={etiqueta}
                className="sr-only"
                checked={marcada}
                onChange={() =>
                  onChange(
                    unica ? [valor] : marcada ? valores.filter((v) => v !== valor) : [...valores, valor],
                  )
                }
              />
              {opciones[valor]}
            </label>
          )
        })}
      </div>
    </fieldset>
  )
}
