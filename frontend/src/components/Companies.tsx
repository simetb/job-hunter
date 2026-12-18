import { useState, type FormEvent } from 'react'
import { isScanOutdated, isTaskActive, type Company, type Preferences, type CompaniesTask } from '../types'
import { useI18n } from '../i18n'
import { Collapsible } from './Collapsible'
import { domainOf } from './Settings'
import { TaskStatus } from './TaskStatus'

const MAX_COMPANIES = 30

const same = (a: string, b: string) => a.trim().toLowerCase() === b.trim().toLowerCase()

interface Props {
  prefs: Preferences
  scan: CompaniesTask | undefined
  onCompanies: (companies: Company[]) => Promise<boolean>
  onRecommend: () => void
}

/** Companies searched first, and the company recommender. */
export function Companies({ prefs, scan, onCompanies, onRecommend }: Props) {
  const { t, translateServerMessage } = useI18n()
  const { companies, job_titles: jobTitles, locations } = prefs
  const [name, setName] = useState('')
  const [website, setWebsite] = useState('')
  const [saving, setSaving] = useState(false)
  const full = companies.length >= MAX_COMPANIES
  const has = (n: string) => companies.some((e) => same(e.name, n))
  const result = scan?.result
  const added = result?.companies.filter((e) => !has(e.name)) ?? []

  const save = async (list: Company[]) => {
    setSaving(true)
    const saved = await onCompanies(list)
    setSaving(false)
    return saved
  }
  const addRecommended = (list: Company[]) =>
    save([...companies, ...list.map(({ name, website }) => ({ name, website }))].slice(0, MAX_COMPANIES))
  const add = async (e: FormEvent) => {
    e.preventDefault()
    if (await save([...companies, { name: name.trim(), website: domainOf(website) || null }])) {
      setName('')
      setWebsite('')
    }
  }

  return (
    <div className="space-y-10">
      <Collapsible id="companies.interest" level="h2" title={t('companies.heading')} count={companies.length} defaultOpen>
        <p className="text-muted max-w-prose text-sm leading-relaxed">
          {t('companies.intro')}
        </p>
        {companies.length > 0 && (
          <ul className="divide-line border-line max-w-prose divide-y border-y">
            {companies.map((e) => (
              <li key={e.name} className="flex items-center justify-between gap-4 py-3 text-sm">
                <div className="min-w-0">
                  <p className="font-medium break-words">{e.name}</p>
                  <p className="text-muted break-words">{e.website ?? t('companies.noCareers')}</p>
                </div>
                <button
                  disabled={saving}
                  onClick={() => save(companies.filter((x) => x !== e))}
                  aria-label={t('companies.removeLabel', { name: e.name })}
                  className="text-muted hover:text-danger shrink-0 px-2 underline underline-offset-4"
                >
                  {t('companies.remove')}
                </button>
              </li>
            ))}
          </ul>
        )}
        <form onSubmit={add} className="max-w-prose">
          <div className="flex flex-wrap items-end gap-2">
            <label className="min-w-40 flex-1">
              <span className="label">{t('companies.company')}</span>
              <input
                required
                maxLength={100}
                value={name}
                disabled={full}
                onChange={(e) => setName(e.target.value)}
                className="field"
              />
            </label>
            <label className="min-w-40 flex-1">
              <span className="label">{t('companies.careers')}</span>
              <input
                maxLength={200}
                value={website}
                disabled={full}
                onChange={(e) => setWebsite(e.target.value)}
                placeholder={t('companies.careersPlaceholder')}
                autoCapitalize="none"
                spellCheck={false}
                className="field"
              />
            </label>
            <button disabled={saving || full || !name.trim() || has(name)} className="button">
              {t('companies.add')}
            </button>
          </div>
          {(full || has(name)) && (
            <p className="text-muted mt-1.5 text-sm">
              {full ? t('companies.max', { max: MAX_COMPANIES }) : t('companies.duplicate')}
            </p>
          )}
        </form>
      </Collapsible>

      <Collapsible id="companies.recommended" level="h2" title={t('companies.recommendedHeading')} defaultOpen>
        <p className="text-muted max-w-prose text-sm leading-relaxed">
          {t('companies.recommendedIntro', {
            titles: jobTitles.join(', ') || t('companies.fallbackTitles'),
            locations: locations.join(', ') || t('companies.fallbackLocations'),
          })}
        </p>
        <div className="flex flex-wrap gap-2">
          <button
            disabled={isTaskActive(scan)}
            onClick={onRecommend}
            className={`button ${result && !isScanOutdated(result, prefs) ? '' : 'button-accent'}`}
          >
            {result ? t('companies.recommendAgain') : t('companies.recommend')}
          </button>
          {added.length > 1 && (
            <button disabled={saving || full} onClick={() => addRecommended(added)} className="button">
              {t('companies.addAll', { count: added.length })}
            </button>
          )}
        </div>
        {scan && <TaskStatus task={scan} text={t('companies.searching')} />}

        {result && (
          <>
            {isScanOutdated(result, prefs) && !isTaskActive(scan) && (
              <p className="text-accent max-w-prose text-sm">
                {t('companies.outdated', {
                  titles: result.search_criteria.job_titles.join(', '),
                  locations: result.search_criteria.locations.join(', '),
                })}
              </p>
            )}
            <p className="max-w-prose text-sm leading-relaxed">{translateServerMessage(result.summary)}</p>
            <Collapsible id="companies.recommendedList" title={t('companies.recommendedHeading')} count={result.companies.length}>
            <ul className="divide-line border-line divide-y border-t">
              {result.companies.map((e) => (
                <li key={e.name} className="flex flex-wrap items-start justify-between gap-x-6 gap-y-3 py-4 text-sm">
                  <div className="min-w-0 max-w-prose flex-1 basis-72 space-y-1">
                    <h3 className="font-medium">{e.name}</h3>
                    <p className="text-muted flex flex-wrap gap-x-4">
                      {e.website && (
                        <a
                          href={`https://${e.website}`}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="hover:text-accent underline underline-offset-4"
                        >
                          {e.website}
                        </a>
                      )}
                      <span>{e.sector}</span>
                      <span>{e.country}</span>
                    </p>
                    <p className="leading-relaxed">{e.reason}</p>
                    <p className="text-muted leading-relaxed">
                      {t(e.confirmed_openings ? 'companies.openings' : 'companies.noOpenings')}
                    </p>
                  </div>
                  {has(e.name) ? (
                    <p className="text-accent py-1.5">{t('companies.added')}</p>
                  ) : (
                    <button
                      disabled={saving || full}
                      onClick={() => addRecommended([e])}
                      aria-label={t('companies.addLabel', { name: e.name })}
                      className="button"
                    >
                      {t('companies.add')}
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
