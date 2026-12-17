interface Props<T extends string> {
  label: string
  options: Record<T, string>
  values: T[]
  onChange: (values: T[]) => void
  /** Only one option at a time. */
  single?: boolean
}

export function Options<T extends string>({ label, options, values, onChange, single }: Props<T>) {
  return (
    <fieldset>
      <legend className="label">{label}</legend>
      <div className="flex flex-wrap gap-2">
        {(Object.keys(options) as T[]).map((value) => {
          const checked = values.includes(value)
          return (
            <label
              key={value}
              className="border-line text-muted hover:text-foreground has-checked:border-accent has-checked:text-foreground has-focus-visible:outline-accent cursor-pointer rounded-md border px-3 py-1.5 text-sm has-focus-visible:outline-2 has-focus-visible:outline-offset-2"
            >
              <input
                type={single ? 'radio' : 'checkbox'}
                name={label}
                className="sr-only"
                checked={checked}
                onChange={() =>
                  onChange(
                    single ? [value] : checked ? values.filter((v) => v !== value) : [...values, value],
                  )
                }
              />
              {options[value]}
            </label>
          )
        })}
      </div>
    </fieldset>
  )
}
