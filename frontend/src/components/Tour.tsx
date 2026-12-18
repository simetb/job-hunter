import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { useI18n, type TranslationKey } from '../i18n'

import { placePopover, type Box } from '../tourPlacement'

export const TOUR_DONE_KEY = 'tourDone'

export function isTourDone(): boolean {
  try {
    return localStorage.getItem(TOUR_DONE_KEY) === '1'
  } catch {
    return false
  }
}

function markTourDone() {
  try {
    localStorage.setItem(TOUR_DONE_KEY, '1')
  } catch {
    // Storage may be unavailable; the tour then simply shows again next time.
  }
}

export interface TourStep {
  /** Value of the `data-tour` attribute of the element to highlight; the first visible match is used. */
  target: string
  /** Prefix of the catalog keys: `<id>.title` and `<id>.text`. */
  id: string
  /** Section the app must show for this step. */
  view?: string
}

export const TOUR_STEPS: TourStep[] = [
  { id: 'language', target: 'language' },
  { id: 'ai', target: 'ai' },
  { id: 'titles', target: 'titles' },
  { id: 'portals', target: 'portals' },
  { id: 'search', target: 'search' },
  { id: 'results', target: 'tab-results', view: 'results' },
  { id: 'evaluate', target: 'tab-evaluate', view: 'evaluate' },
  { id: 'applications', target: 'tab-applications', view: 'applications' },
  { id: 'documents', target: 'tab-documents', view: 'documents' },
  { id: 'settings', target: 'tab-settings', view: 'settings' },
  { id: 'start', target: 'tab-start', view: 'start' },
]

const PADDING = 6

/** First element with the tour target that is actually displayed, or null. */
export function findTarget(target: string): HTMLElement | null {
  const candidates = document.querySelectorAll<HTMLElement>(`[data-tour="${CSS.escape(target)}"]`)
  for (const el of candidates) {
    if (el.getClientRects().length && el.offsetWidth > 0 && el.offsetHeight > 0) return el
  }
  return null
}

interface Props {
  steps?: TourStep[]
  /** Called to show the section a step needs. */
  onView: (view: string) => void
  /** Called when the tour ends, whether finished, skipped or closed. */
  onClose: () => void
}

/** Guided tour: dims the page, highlights one element at a time and explains it. No dependencies. */
export function Tour({ steps = TOUR_STEPS, onView, onClose }: Props) {
  const { t } = useI18n()
  const [index, setIndex] = useState(0)
  const [box, setBox] = useState<Box | null>(null)
  const [position, setPosition] = useState<{ top: number; left: number } | null>(null)
  const popover = useRef<HTMLDivElement>(null)
  const next = useRef<HTMLButtonElement>(null)
  const returnFocus = useRef<Element | null>(document.activeElement)
  const step = steps[index]
  const last = index === steps.length - 1

  const close = useCallback(() => {
    markTourDone()
    onClose()
  }, [onClose])

  // Shows the section the step needs.
  useEffect(() => {
    if (step.view) onView(step.view)
    // onView is intentionally not a dependency: only a step change should switch sections.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [index])

  // Measures the target (and the popover) and keeps them in sync with scrolling and resizing.
  useLayoutEffect(() => {
    let scrolled = false
    const measure = () => {
      const el = findTarget(step.target)
      if (el && !scrolled) {
        scrolled = true
        el.scrollIntoView({ block: 'center', inline: 'nearest' })
      }
      const rect = el?.getBoundingClientRect()
      const found = rect
        ? { top: rect.top - PADDING, left: rect.left - PADDING, width: rect.width + 2 * PADDING, height: rect.height + 2 * PADDING }
        : null
      const size = popover.current
        ? { width: popover.current.offsetWidth, height: popover.current.offsetHeight }
        : { width: 352, height: 220 }
      const viewport = { width: window.innerWidth, height: window.innerHeight }
      setBox((old) => (JSON.stringify(old) === JSON.stringify(found) ? old : found))
      const placed = placePopover(found, size, viewport)
      setPosition((old) => (old && old.top === placed.top && old.left === placed.left ? old : placed))
    }
    measure()
    // The section may need a moment to render, and smooth scrolling to settle.
    const timers = [60, 250, 600].map((delay) => window.setTimeout(() => { scrolled = false; measure() }, delay))
    window.addEventListener('resize', measure)
    window.addEventListener('scroll', measure, true)
    return () => {
      timers.forEach(clearTimeout)
      window.removeEventListener('resize', measure)
      window.removeEventListener('scroll', measure, true)
    }
  }, [index, step.target])

  // Focus: into the popover on each step, back to where it was when the tour closes.
  useEffect(() => next.current?.focus(), [index])
  useEffect(() => {
    const origin = returnFocus.current
    return () => {
      if (origin instanceof HTMLElement && document.contains(origin)) origin.focus()
    }
  }, [])

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Escape') {
      e.preventDefault()
      e.stopPropagation()
      close()
      return
    }
    if (e.key !== 'Tab' || !popover.current) return
    const items = [...popover.current.querySelectorAll<HTMLElement>('button:not([disabled])')]
    if (!items.length) return
    const first = items[0]
    const final = items[items.length - 1]
    if (e.shiftKey && document.activeElement === first) {
      e.preventDefault()
      final.focus()
    } else if (!e.shiftKey && document.activeElement === final) {
      e.preventDefault()
      first.focus()
    } else if (!popover.current.contains(document.activeElement)) {
      e.preventDefault()
      first.focus()
    }
  }

  // Escape and Tab also while focus is somewhere else on the page.
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if (popover.current?.contains(e.target as Node)) return
      if (e.key === 'Escape') close()
      else if (e.key === 'Tab') {
        e.preventDefault()
        next.current?.focus()
      }
    }
    document.addEventListener('keydown', handler)
    return () => document.removeEventListener('keydown', handler)
  }, [close])

  return (
    <div className="fixed inset-0 z-50" onKeyDown={onKeyDown}>
      {/* Blocks interaction with the page while the tour is open. */}
      <div className="absolute inset-0" aria-hidden />
      {box ? (
        <div
          aria-hidden
          className="pointer-events-none fixed rounded-md ring-2 ring-accent transition-all duration-200"
          style={{ top: box.top, left: box.left, width: box.width, height: box.height, boxShadow: '0 0 0 9999px rgba(0, 0, 0, 0.6)' }}
        />
      ) : (
        <div aria-hidden className="pointer-events-none fixed inset-0 bg-black/60" />
      )}
      <div
        ref={popover}
        role="dialog"
        aria-modal="true"
        aria-label={t('tour.dialog')}
        aria-describedby="tour-text"
        className="bg-panel border-line fixed w-[22rem] max-w-[calc(100vw-1.5rem)] rounded-lg border p-5 shadow-xl"
        style={{ top: position?.top ?? 0, left: position?.left ?? 0, visibility: position ? 'visible' : 'hidden' }}
      >
        <p className="text-muted text-xs tabular-nums">{t('tour.counter', { current: index + 1, total: steps.length })}</p>
        <h2 className="mt-1 text-base font-semibold">{t(`tour.${step.id}.title` as TranslationKey)}</h2>
        <p id="tour-text" className="text-muted mt-2 text-sm leading-relaxed">
          {t(`tour.${step.id}.text` as TranslationKey)}
        </p>
        <div className="mt-4 flex items-center justify-between gap-3">
          <button type="button" onClick={close} className="text-muted hover:text-foreground text-sm underline underline-offset-4">
            {t('tour.skip')}
          </button>
          <div className="flex gap-2">
            {index > 0 && (
              <button type="button" onClick={() => setIndex(index - 1)} className="button">
                {t('tour.back')}
              </button>
            )}
            <button
              ref={next}
              type="button"
              onClick={() => (last ? close() : setIndex(index + 1))}
              className="bg-accent text-background rounded-md px-4 py-2 text-sm font-semibold hover:brightness-110"
            >
              {last ? t('tour.done') : t('tour.next')}
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
