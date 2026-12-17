import { useId, useState } from 'react'
import { useI18n } from '../i18n'

interface Props {
  label: string
  values: string[]
  onChange: (values: string[]) => void
  example: string
}

/** Editable list: Enter or comma adds; the cross removes. */
export function TextList({ label, values, onChange, example }: Props) {
  const { t } = useI18n()
  const id = useId()
  const [text, setText] = useState('')

  const add = () => {
    const added = text
      .split(',')
      .map((v) => v.trim())
      .filter(Boolean)
    if (added.length) onChange([...new Set([...values, ...added])])
    setText('')
  }

  return (
    <div>
      <label htmlFor={id} className="label">
        {label}
      </label>
      <div className="field focus-within:border-accent flex flex-wrap gap-1.5 !p-1.5">
        {values.map((value) => (
          <span key={value} className="bg-line flex max-w-full items-center rounded pl-2 text-sm">
            <span className="truncate">{value}</span>
            <button
              type="button"
              aria-label={t('textList.remove', { value })}
              onClick={() => onChange(values.filter((v) => v !== value))}
              className="text-muted hover:text-foreground px-2 py-1"
            >
              ×
            </button>
          </span>
        ))}
        <input
          id={id}
          value={text}
          maxLength={100}
          placeholder={values.length ? t('textList.add') : example}
          onChange={(e) => setText(e.target.value)}
          onBlur={add}
          onKeyDown={(e) => {
            if (e.key === 'Enter' || e.key === ',') {
              e.preventDefault()
              add()
            } else if (e.key === 'Backspace' && !text) {
              onChange(values.slice(0, -1))
            }
          }}
          className="placeholder:text-muted min-w-24 flex-1 bg-transparent px-1.5 py-1 text-sm outline-none"
        />
      </div>
    </div>
  )
}
