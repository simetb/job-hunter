import { useI18n } from '../i18n'
import type { AppAlert } from '../types'

/** The text of an alert in the interface language; the server's own text when the kind is not in the catalog. */
export function useAlertText() {
  const { t } = useI18n()
  return (alert: AppAlert) => {
    const key = `alerts.${alert.kind}`
    const text = t(key as never, alert.values)
    return text === key ? alert.text : text
  }
}

/** Unseen alerts, dismissible, at the top of the screen. */
export function AlertBanner({ alerts, onDismiss }: { alerts: AppAlert[]; onDismiss: (id: string) => void }) {
  const { t } = useI18n()
  const text = useAlertText()
  if (!alerts.length) return null
  return (
    <div className="fixed top-4 right-4 z-50 flex w-[calc(100vw-2rem)] max-w-sm flex-col gap-2" role="region" aria-label={t('alerts.region')}>
      {alerts.map((alert) => (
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
