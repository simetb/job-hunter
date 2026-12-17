import { useEffect, useState } from 'react'
import { api, errorMessage } from '../api'
import { useI18n } from '../i18n'

/** The Chrome chosen when applying, when the account has several connected. */
export function Browser() {
  const { t } = useI18n()
  const [name, setName] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => void api.browser().then((n) => setName(n?.name ?? null), (e) => setError(errorMessage(e))), [])

  const forget = () => api.forgetBrowser().then(() => setName(null), (e) => setError(errorMessage(e)))

  return (
    <section aria-labelledby="heading-browser" className="space-y-3">
      <h2 id="heading-browser" className="font-semibold">
        {t('browser.heading')}
      </h2>
      <p className="text-muted max-w-prose text-sm leading-relaxed">
        {name ? t('browser.chosen', { name }) : t('browser.unchosen')}
      </p>
      {name && (
        <button onClick={forget} className="button">
          {t('browser.forget')}
        </button>
      )}
      {error && <p className="text-danger text-sm">{error}</p>}
    </section>
  )
}
