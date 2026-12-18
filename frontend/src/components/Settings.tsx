import { useState, type FormEvent } from 'react'
import { isScanOutdated, isTaskActive, type Portal, type Preferences, type PortalsTask } from '../types'
import { useI18n } from '../i18n'
import { Collapsible } from './Collapsible'
import { TaskStatus } from './TaskStatus'

const MAX_PORTALS = 10

const ACCESS = {
  open: 'settings.access.open',
  limited: 'settings.access.limited',
  unchecked: 'settings.access.unchecked',
} as const

export const domainOf = (text: string) =>
  text
    .trim()
    .toLowerCase()
    .replace(/^[a-z]+:\/\//, '')
    .split('/')[0]
    .replace(/^www\./, '')

/** "cl.computrabajo.com" is "Computrabajo". */
function nameOf(domain: string) {
  const name = domain
    .split('.')
    .slice(0, -1)
    .reduce((a, b) => (b.length >= a.length ? b : a), '')
  return name.charAt(0).toUpperCase() + name.slice(1)
}

interface Props {
  prefs: Preferences
  scan: PortalsTask | undefined
  onPortals: (portals: Portal[]) => Promise<boolean>
  onRecommend: () => void
}

export function Settings({ prefs, scan, onPortals, onRecommend }: Props) {
  const { t, translateServerMessage } = useI18n()
  const { portals, job_titles: jobTitles, locations } = prefs
  const [website, setWebsite] = useState('')
  const [saving, setSaving] = useState(false)
  const full = portals.length >= MAX_PORTALS
  const has = (domain: string) => portals.some((p) => p.domain === domain)
  const duplicate = has(domainOf(website))

  const save = async (added: Portal[]) => {
    setSaving(true)
    const saved = await onPortals(added)
    setSaving(false)
    return saved
  }
  const add = async (e: FormEvent) => {
    e.preventDefault()
    const domain = domainOf(website)
    if (await save([...portals, { name: nameOf(domain) || domain, domain }])) setWebsite('')
  }

  return (
    <div className="space-y-10">
      <Collapsible id="settings.portals" level="h2" title={t('settings.heading')} count={portals.length} defaultOpen>
        <ul className="divide-line border-line max-w-prose divide-y border-y">
          {portals.map((p) => (
            <li key={p.domain} className="flex items-center justify-between gap-4 py-3 text-sm">
              <div className="min-w-0">
                <p className="font-medium break-words">{p.name}</p>
                <p className="text-muted break-words">{p.domain}</p>
              </div>
              {portals.length > 1 && (
                <button
                  disabled={saving}
                  onClick={() => save(portals.filter((x) => x !== p))}
                  aria-label={t('settings.removeLabel', { name: p.name })}
                  className="text-muted hover:text-danger shrink-0 px-2 underline underline-offset-4"
                >
                  {t('settings.remove')}
                </button>
              )}
            </li>
          ))}
        </ul>
        <form onSubmit={add} className="max-w-prose">
          <label htmlFor="web-portal" className="label">
            {t('settings.addWebsite')}
          </label>
          <div className="flex gap-2">
            <input
              id="web-portal"
              required
              maxLength={200}
              value={website}
              disabled={full}
              onChange={(e) => setWebsite(e.target.value)}
              placeholder={t('settings.websitePlaceholder')}
              autoCapitalize="none"
              spellCheck={false}
              aria-describedby="hint-portal"
              className="field"
            />
            <button disabled={saving || full || duplicate} className="button">
              {t('settings.add')}
            </button>
          </div>
          <p id="hint-portal" className="text-muted mt-1.5 text-sm">
            {full
              ? t('settings.max', { max: MAX_PORTALS })
              : duplicate
                ? t('settings.duplicate')
                : t('settings.addHint')}
          </p>
        </form>
      </Collapsible>

      <Collapsible id="settings.recommended" level="h2" title={t('settings.recommendedHeading')} defaultOpen>
        <p className="text-muted max-w-prose text-sm leading-relaxed">
          {t('settings.recommendedIntro', {
            titles: jobTitles.join(', ') || t('settings.fallbackTitles'),
            locations: locations.join(', ') || t('settings.fallbackLocations'),
          })}
        </p>
        <button
          disabled={isTaskActive(scan)}
          onClick={onRecommend}
          className={`button ${scan?.result && !isScanOutdated(scan.result, prefs) ? '' : 'button-accent'}`}
        >
          {scan?.result ? t('settings.recommendAgain') : t('settings.recommend')}
        </button>
        {scan && <TaskStatus task={scan} text={t('settings.searching')} />}

        {scan?.result && (
          <>
            {isScanOutdated(scan.result, prefs) && !isTaskActive(scan) && (
              <p className="text-accent max-w-prose text-sm">
                {t('settings.outdated', {
                  titles: scan.result.search_criteria.job_titles.join(', '),
                  locations: scan.result.search_criteria.locations.join(', '),
                })}
              </p>
            )}
            <p className="max-w-prose text-sm leading-relaxed">{translateServerMessage(scan.result.summary)}</p>
            <Collapsible id="settings.recommendedList" title={t('settings.recommendedHeading')} count={scan.result.portals.length}>
            <ul className="divide-line border-line divide-y border-t">
              {scan.result.portals.map((p) => (
                <li key={p.domain} className="flex flex-wrap items-start justify-between gap-x-6 gap-y-3 py-4 text-sm">
                  <div className="min-w-0 max-w-prose flex-1 basis-72 space-y-1">
                    <h3 className="font-medium">{p.name}</h3>
                    <p className="text-muted flex flex-wrap gap-x-4">
                      <a
                        href={`https://${p.domain}`}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="hover:text-accent underline underline-offset-4"
                      >
                        {p.domain}
                      </a>
                      <span>{p.country}</span>
                      <span>{t(p.specialized ? 'settings.specialized' : 'settings.general')}</span>
                    </p>
                    <p className="leading-relaxed">{p.reason}</p>
                    <p className="text-muted leading-relaxed">{t(ACCESS[p.access])}</p>
                  </div>
                  {has(p.domain) ? (
                    <p className="text-accent py-1.5">{t('settings.added')}</p>
                  ) : (
                    <button
                      disabled={saving || full}
                      onClick={() => save([...portals, { name: p.name, domain: p.domain }])}
                      aria-label={t('settings.addLabel', { name: p.name })}
                      className="button"
                    >
                      {t('settings.add')}
                    </button>
                  )}
                </li>
              ))}
            </ul>
            </Collapsible>
          </>
        )}
      </Collapsible>
    </div>
  )
}
