import { useEffect, useId, useRef, useState } from 'react'
import { api } from '../api'
import { LANGUAGES, useI18n, type Lang } from '../i18n'
import type { Preferences } from '../types'

// Inline SVG flags: Windows does not render flag emoji.
function UkFlag() {
  return (
    <svg viewBox="0 0 60 30" aria-hidden className="h-4 w-8 shrink-0 rounded-sm">
      <clipPath id="uk-clip">
        <path d="M0 0v30h60V0z" />
      </clipPath>
      <clipPath id="uk-diagonal">
        <path d="M30 15h30v15zv15H0zH0V0zV0h30z" />
      </clipPath>
      <g clipPath="url(#uk-clip)">
        <path d="M0 0v30h60V0z" fill="#012169" />
        <path d="M0 0l60 30m0-30L0 30" stroke="#fff" strokeWidth="6" />
        <path d="M0 0l60 30m0-30L0 30" clipPath="url(#uk-diagonal)" stroke="#C8102E" strokeWidth="4" />
        <path d="M30 0v30M0 15h60" stroke="#fff" strokeWidth="10" />
        <path d="M30 0v30M0 15h60" stroke="#C8102E" strokeWidth="6" />
      </g>
    </svg>
  )
}

function SpainFlag() {
  return (
    <svg viewBox="0 0 60 30" aria-hidden className="h-4 w-8 shrink-0 rounded-sm">
      <rect width="60" height="30" fill="#AA151B" />
      <rect y="7.5" width="60" height="15" fill="#F1BF00" />
    </svg>
  )
}

const OPTIONS: Record<Lang, { name: string; Flag: () => React.JSX.Element }> = {
  en: { name: 'English', Flag: UkFlag },
  es: { name: 'Español', Flag: SpainFlag },
}

/**
 * Language menu with flag and name. The choice applies at once and is then saved in the backend
 * preferences; if the backend is unreachable the choice still holds for this browser (localStorage).
 */
export function LanguageSelector({ onSaved }: { onSaved?: (prefs: Preferences) => void }) {
  const { t, lang, setLang } = useI18n()
  const [open, setOpen] = useState(false)
  const root = useRef<HTMLDivElement>(null)
  const menu = useId()

  useEffect(() => {
    if (!open) return
    const close = (e: MouseEvent | KeyboardEvent) => {
      if (e instanceof KeyboardEvent ? e.key === 'Escape' : !root.current?.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('mousedown', close)
    document.addEventListener('keydown', close)
    return () => {
      document.removeEventListener('mousedown', close)
      document.removeEventListener('keydown', close)
    }
  }, [open])

  const choose = (next: Lang) => {
    setOpen(false)
    if (next === lang) return
    setLang(next)
    api.saveLanguage(next).then((prefs) => onSaved?.(prefs), () => {})
  }

  const { Flag, name } = OPTIONS[lang]
  return (
    <div ref={root} className="relative">
      <button
        type="button"
        aria-label={t('language.label')}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={menu}
        onClick={() => setOpen(!open)}
        className="button flex items-center gap-2"
      >
        <Flag />
        <span>{name}</span>
      </button>
      {open && (
        <ul id={menu} role="menu" className="bg-panel border-line absolute right-0 z-10 mt-1 min-w-full rounded-md border p-1 shadow-lg">
          {LANGUAGES.map((code) => {
            const { Flag: OptionFlag, name: optionName } = OPTIONS[code]
            return (
              <li key={code} role="none">
                <button
                  type="button"
                  role="menuitemradio"
                  aria-checked={code === lang}
                  onClick={() => choose(code)}
                  className="hover:bg-field aria-checked:text-accent flex w-full items-center gap-2 rounded px-2 py-1.5 text-left text-sm whitespace-nowrap"
                >
                  <OptionFlag />
                  {optionName}
                </button>
              </li>
            )
          })}
        </ul>
      )}
    </div>
  )
}
