import { useI18n } from '../i18n'
import type { AppAlert } from '../types'

/** The text of an alert in the interface language; the server's own text when the kind is not in the catalog. */
export function useAlertText() {
  const { t } = useI18n()
  return (alert: AppAlert) => {
    const key = `alerts.${alert.kind}`
    const values = { ...alert.values }
    // The reason was rendered in the language active when the alert was raised; follow the current one.
    if (typeof values.reason_code === 'string') {
      const reasonKey = `attentionReason.${values.reason_code}`
      const reason = t(reasonKey as never)
      if (reason !== reasonKey) values.reason = reason
    }
    const text = t(key as never, values)
    return text === key ? alert.text : text
  }
}

/** The newest alerts shown at once; older ones wait until these are dismissed. */
const MAX_SHOWN = 3

/** Unseen alerts, dismissible, at the bottom right of the screen, where they do not cover the main controls. */
export function AlertBanner({ alerts, onDismiss }: { alerts: AppAlert[]; onDismiss: (id: string) => void }) {
  const { t } = useI18n()
  const text = useAlertText()
  if (!alerts.length) return null
  const shown = [...alerts].sort((a, b) => b.created.localeCompare(a.created)).slice(0, MAX_SHOWN)
  return (
    <div className="fixed right-4 bottom-4 z-50 flex w-[calc(100vw-2rem)] max-w-sm flex-col gap-2" role="region" aria-label={t('alerts.region')}>
      {alerts.length > shown.length && (
        <button
          onClick={() => alerts.forEach((alert) => onDismiss(alert.id))}
          className="border-line bg-panel text-muted hover:text-foreground self-end rounded-md border px-3 py-1 text-xs shadow-lg"
        >
          {t('alerts.dismissAll', { count: alerts.length })}
        </button>
      )}
      {shown.map((alert) => (
        <div
          key={alert.id}
          role="status"
          className="border-line bg-panel flex items-start gap-3 rounded-md border px-4 py-3 text-sm shadow-lg"
        >
          <p className="flex-1">{text(alert)}</p>
          <button
            onClick={() => onDismiss(alert.id)}
            aria-label={t('alerts.dismiss')}
            className="text-muted hover:text-foreground -mr-1 shrink-0 px-1 text-lg leading-none"
          >
            ×
          </button>
        </div>
      ))}
    </div>
  )
}
