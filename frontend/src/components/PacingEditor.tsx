import { useI18n } from '../i18n'
import { isPacingValid, withPacing } from '../pacing'
import { LINKEDIN_DOMAIN, OTHER_PORTALS, pacingFor, type ApplyPacing, type Pacing, type Portal } from '../types'

export { arePacingsValid } from '../pacing'

/** Warning triangle; decorative, the text next to it carries the meaning. */
export function WarningIcon({ className = '' }: { className?: string }) {
  return (
    <svg
      aria-hidden
      viewBox="0 0 24 24"
      width="20"
      height="20"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={`shrink-0 ${className}`}
    >
      <path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0Z" />
      <path d="M12 9v4" />
      <path d="M12 17h.01" />
    </svg>
  )
}

interface Props {
  pacing: ApplyPacing
  /** Pacing keys to show, in order. */
  keys: string[]
  portals: Portal[]
  onChange: (pacing: ApplyPacing) => void
  disabled?: boolean
}

const number = (value: string) => (value === '' ? 0 : Number(value))

/** Minutes between applications and daily limit for each portal the batch applies to. */
export function PacingEditor({ pacing, keys, portals, onChange, disabled }: Props) {
  const { t } = useI18n()
  const name = (key: string) =>
    key === OTHER_PORTALS
      ? t('batch.pacing.other')
      : (portals.find((p) => p.domain === key)?.name ?? (key === LINKEDIN_DOMAIN ? 'LinkedIn' : key))

  return (
    <div className="space-y-3">
      <p className="text-danger flex gap-2 leading-relaxed" title={t('batch.pacing.warningTitle')}>
        <WarningIcon className="mt-0.5" />
        <span>{t('batch.pacing.warning')}</span>
      </p>
      <ul className="space-y-3">
        {keys.map((key) => {
          const value = pacingFor(key, pacing)
          const valid = isPacingValid(value)
          const set = (patch: Partial<Pacing>) => onChange(withPacing(pacing, key, { ...value, ...patch }))
          return (
            <li key={key} className="border-line space-y-2 rounded-md border p-3">
              <p className="font-medium">{name(key)}</p>
              <div className="flex flex-wrap items-end gap-x-4 gap-y-2">
                <label className="block">
                  <span className="text-muted block">{t('batch.pacing.min')}</span>
                  <input
                    type="number"
                    min={1}
                    max={240}
                    disabled={disabled}
                    value={value.min_minutes || ''}
                    onChange={(e) => set({ min_minutes: number(e.target.value) })}
                    className="field !w-24 !py-1.5 tabular-nums"
                  />
                </label>
                <label className="block">
                  <span className="text-muted block">{t('batch.pacing.max')}</span>
                  <input
                    type="number"
                    min={1}
                    max={240}
                    disabled={disabled}
                    value={value.max_minutes || ''}
                    onChange={(e) => set({ max_minutes: number(e.target.value) })}
                    className="field !w-24 !py-1.5 tabular-nums"
                  />
                </label>
                <label className="block">
                  <span className="text-muted block">{t('batch.pacing.cap')}</span>
                  <input
                    type="number"
                    min={1}
                    max={500}
                    disabled={disabled}
                    value={value.daily_cap ?? ''}
                    placeholder={t('batch.pacing.noCap')}
                    onChange={(e) => set({ daily_cap: e.target.value === '' ? null : Number(e.target.value) })}
                    className="field !w-28 !py-1.5 tabular-nums"
                  />
                </label>
              </div>
              {!valid && (
                <p role="alert" className="text-danger">
                  {t('batch.pacing.invalid')}
                </p>
              )}
            </li>
          )
        })}
      </ul>
    </div>
  )
}
