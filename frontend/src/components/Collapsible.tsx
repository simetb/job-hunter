import { useId, useState, type ReactNode } from 'react'
import { initialOpen } from '../collapseState'
import { useI18n } from '../i18n'

export { COLLAPSE_THRESHOLD } from '../collapseState'

const PREFIX = 'jh.collapse.'

function readOpen(id: string): boolean | null {
  try {
    const stored = localStorage.getItem(PREFIX + id)
    return stored === null ? null : stored === '1'
  } catch {
    return null
  }
}

interface Props {
  /** Stable key that remembers the open/closed state of this list in localStorage. */
  id: string
  title: ReactNode
  /** Number of items; shown next to the title and used for the default state. */
  count?: number
  /** Initial state when nothing is remembered; by default open unless `count` > COLLAPSE_THRESHOLD. */
  defaultOpen?: boolean
  /** `h2` for page sections, `h3` (default) for lists inside them. */
  /** `id` of the heading element, for links that scroll to it. */
  headingId?: string
  level?: 'h2' | 'h3' | 'h4'
  className?: string
  children: ReactNode
}

/** Accessible disclosure: a button with a chevron, title and item count; the state is remembered per list. */
export function Collapsible({ id, title, count, defaultOpen, headingId, level: Heading = 'h3', className = '', children }: Props) {
  const { t } = useI18n()
  const panel = useId()
  const [open, setOpen] = useState<boolean>(
    () => initialOpen(readOpen(id), defaultOpen, count),
  )

  const toggle = () => {
    const next = !open
    setOpen(next)
    try {
      localStorage.setItem(PREFIX + id, next ? '1' : '0')
    } catch {
      // Not remembered; the section still works.
    }
  }

  return (
    <div className={className}>
      <Heading id={headingId} className="font-semibold">
        <button
          type="button"
          onClick={toggle}
          aria-expanded={open}
          aria-controls={panel}
          className="hover:text-accent focus-visible:outline-accent flex w-full items-center gap-2 py-1 text-left"
        >
          <svg
            aria-hidden="true"
            viewBox="0 0 20 20"
            className={`text-muted h-4 w-4 shrink-0 transition-transform ${open ? 'rotate-90' : ''}`}
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <path d="M7 4l6 6-6 6" />
          </svg>
          <span className="min-w-0 break-words">{title}</span>
          {count !== undefined && (
            <span
              aria-label={t('collapsible.count', { count })}
              className="bg-line text-muted rounded-full px-2 text-xs font-normal tabular-nums"
            >
              {count}
            </span>
          )}
        </button>
      </Heading>
      <div id={panel} hidden={!open} className="mt-2 space-y-3">
        {children}
      </div>
    </div>
  )
}
