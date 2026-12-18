import { useEffect, useRef, useState } from 'react'
import { api, errorMessage } from '../api'
import type { Cv, Preferences, Provider } from '../types'
import { TextList } from './TextList'
import { Options } from './Options'
import { ModelSelector } from './ModelSelector'
import { LanguageSelector } from './LanguageSelector'
import { askNotificationPermission } from '../notifications'
import { useI18n, type TranslationKey } from '../i18n'

interface Props {
  initial: Preferences
  searching: boolean
  primaryCv: Cv | undefined
  hasProfile: boolean
  onManage: () => void
  onSettings: () => void
  /** Starts the guided tour. */
  onTour: () => void
  /** AIs ready to use, or null while still checking. */
  configured: Provider[] | null
  onGettingStarted: () => void
  /** Asks for portals for the saved job titles and locations. */
  onRecommend: () => Promise<void>
  /** Same, for companies. */
  onRecommendCompanies: () => Promise<void>
  onSaved: (prefs: Preferences) => void
  onSearch: () => Promise<void>
}

type NumberField =
  | 'min_salary'
  | 'max_age_days'
  | 'min_match'
  | 'max_results'

const REQUIRED = ['search_types', 'job_titles', 'locations', 'work_modes', 'experience_levels'] as const

/** Options with a label per value, translated with `searchConfig.<group>.<value>`. */
const labels = <T extends string>(
  t: (key: TranslationKey) => string,
  group: string,
  values: readonly T[],
) => Object.fromEntries(values.map((value) => [value, t(`searchConfig.${group}.${value}` as TranslationKey)])) as Record<T, string>

export function SearchConfig({
  initial,
  searching,
  primaryCv,
  hasProfile,
  onManage,
  onSettings,
  onTour,
  configured,
  onGettingStarted,
  onRecommend,
  onRecommendCompanies,
  onSaved,
  onSearch,
}: Props) {
  const { t, formatNumber } = useI18n()
  const form = useRef<HTMLFormElement>(null)
  const [edited, setPrefs] = useState(initial)
  // Portals, companies and language are changed elsewhere, which saves them on its own.
  const prefs = { ...edited, portals: initial.portals, companies: initial.companies, language: initial.language,
    notify_on_search_finish: initial.notify_on_search_finish,
  }
  // The AI is also chosen in "Getting started", which saves it on its own.
  useEffect(() => setPrefs((current) => ({ ...current, ai_provider: initial.ai_provider })), [initial.ai_provider])
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState<{ text: string; error: boolean } | null>(null)

  const unsaved = JSON.stringify(prefs) !== JSON.stringify(initial)

  const change = (changes: Partial<Preferences>) => {
    setPrefs((current) => ({ ...current, ...changes }))
    setNotice(null)
  }

  const save = async () => {
    for (const field of REQUIRED) {
      if (!prefs[field].length) throw new Error(t(`searchConfig.required.${field}`))
    }
    const saved = await api.savePreferences(prefs)
    setPrefs(saved)
    onSaved(saved)
  }

  // Saved at once, like the language: it is not part of the search. The browser permission is asked only now.
  const toggleNotify = async (enabled: boolean) => {
    setNotice(null)
    try {
      const permission = enabled ? await askNotificationPermission() : 'granted'
      onSaved(await api.saveNotifyOnSearchFinish(enabled))
      // Still on: the alert appears inside the app (and on the desktop, when the app has one).
      if (permission === 'denied') setNotice({ text: t('alerts.permissionDenied'), error: false })
    } catch (e) {
      setNotice({ text: errorMessage(e), error: true })
    }
  }

  const withJobs = prefs.search_types.includes('jobs')
  const withPosts = prefs.search_types.includes('posts')

  const run = async (action: () => Promise<void>, success: string | null) => {
    if (!form.current?.reportValidity()) return
    setBusy(true)
    setNotice(null)
    try {
      await action()
      if (success) setNotice({ text: success, error: false })
    } catch (e) {
      setNotice({ text: errorMessage(e), error: true })
    } finally {
      setBusy(false)
    }
  }

  const numberField = (field: NumberField, label: string, min: number, max: number) => (
    <label>
      <span className="label">{label}</span>
      <input
        type="number"
        required
        min={min}
        max={max}
        step={1}
        value={Number.isNaN(prefs[field]) ? '' : prefs[field]}
        onChange={(e) => change({ [field]: e.target.valueAsNumber })}
        className="field tabular-nums"
      />
    </label>
  )

  return (
    <form
      ref={form}
      onSubmit={(e) => {
        e.preventDefault()
        run(save, t('searchConfig.saved'))
      }}
      className="flex h-full flex-col"
    >
      <div className="relative space-y-6 p-5 sm:p-6 lg:min-h-0 lg:flex-1 lg:overflow-y-auto">
        <header>
          <div className="flex items-start justify-between gap-3">
            <h1>
              <img src="/logo.png" alt="Job Hunter" width={553} height={176} className="h-14 w-auto" />
            </h1>
            <div className="flex items-center gap-2">
              <button type="button" onClick={onTour} title={t('tour.guideTitle')} className="button">
                {t('tour.guide')}
              </button>
              <span data-tour="language">
                <LanguageSelector onSaved={onSaved} />
              </span>
            </div>
          </div>
          <h2 className="text-muted mt-3 text-sm">{t('searchConfig.title')}</h2>
        </header>

        <div data-tour="ai" className="space-y-6">
        <AiChoice
          configured={configured}
          selected={prefs.ai_provider}
          onChange={(aiProvider) => change({ ai_provider: aiProvider })}
          onGettingStarted={onGettingStarted}
        />
        {prefs.ai_provider === 'api' && (
          <button
            type="button"
            onClick={onSettings}
            className="hover:text-accent block text-sm underline underline-offset-4"
          >
            {t('searchConfig.configureExternalAi')}
          </button>
        )}
        <ModelSelector
          provider={prefs.ai_provider}
          models={prefs.models}
          onChange={(models) => change({ models })}
        />
        </div>
        <div data-tour="titles" className="space-y-6">
        <TextList
          label={t('searchConfig.jobTitles')}
          values={prefs.job_titles}
          onChange={(jobTitles) => change({ job_titles: jobTitles })}
          example={t('searchConfig.jobTitlesExample')}
        />
        <TextList
          label={t('searchConfig.locations')}
          values={prefs.locations}
          onChange={(locations) => change({ locations })}
          example={t('searchConfig.locationsExample')}
        />
        </div>
        <div>
          <Options
            label={t('searchConfig.searchType')}
            options={labels(t, 'searchType', ['jobs', 'posts'] as const)}
            values={prefs.search_types}
            onChange={(searchTypes) => change({ search_types: searchTypes })}
          />
          <p className="text-muted mt-1.5 text-sm">
            {withPosts
              ? t('searchConfig.searchTypeHint.posts')
              : t('searchConfig.searchTypeHint.jobs')}
          </p>
          {withPosts && prefs.ai_provider !== 'codex' && (
            <p className="text-muted mt-1.5 text-sm">
              {t('searchConfig.postsWarning', { provider: t(`searchConfig.provider.${prefs.ai_provider}`) })}
            </p>
          )}
        </div>
        {withJobs && (
          <div data-tour="portals">
            <p className="label">{t('searchConfig.portals')}</p>
            <p className="text-muted text-sm break-words">
              {t('searchConfig.portalsList', { names: prefs.portals.map((p) => p.name).join(', ') })}
            </p>
            <div className="mt-1 flex flex-wrap gap-x-5 gap-y-1 text-sm">
              <button
                type="button"
                onClick={onSettings}
                className="hover:text-accent underline underline-offset-4"
              >
                {t('searchConfig.changePortals')}
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() =>
                  run(async () => {
                    if (unsaved) await save()
                    await onRecommend()
                  }, null)
                }
                className="hover:text-accent underline underline-offset-4 disabled:opacity-50"
              >
                {t('searchConfig.recommend')}
              </button>
            </div>
          </div>
        )}
        <div data-tour="portals">
          <p className="label">{t('searchConfig.companies')}</p>
          <p className="text-muted text-sm break-words">
            {prefs.companies.length
              ? t('searchConfig.companiesList', { names: prefs.companies.map((c) => c.name).join(', ') })
              : t('searchConfig.companiesNone')}
          </p>
          <div className="mt-1 flex flex-wrap gap-x-5 gap-y-1 text-sm">
            <button type="button" onClick={onSettings} className="hover:text-accent underline underline-offset-4">
              {t('searchConfig.changeCompanies')}
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() =>
                run(async () => {
                  if (unsaved) await save()
                  await onRecommendCompanies()
                }, null)
              }
              className="hover:text-accent underline underline-offset-4 disabled:opacity-50"
            >
              {t('searchConfig.recommend')}
            </button>
          </div>
        </div>
        <Options
          label={t('searchConfig.workMode')}
          options={labels(t, 'workMode', ['remote', 'hybrid', 'onsite'] as const)}
          values={prefs.work_modes}
          onChange={(workModes) => change({ work_modes: workModes })}
        />
        <Options
          label={t('searchConfig.experienceLevel')}
          options={labels(t, 'experienceLevel', ['internship', 'junior', 'mid-level', 'senior', 'lead'] as const)}
          values={prefs.experience_levels}
          onChange={(experienceLevels) => change({ experience_levels: experienceLevels })}
        />

        <div>
          <div className="grid grid-cols-[1fr_6rem] gap-3">
            {numberField('min_salary', t('searchConfig.minSalary'), 0, 100_000_000_000)}
            <label>
              <span className="label">{t('searchConfig.currency')}</span>
              <input
                required
                pattern="[A-Z]{3}"
                maxLength={3}
                title={t('searchConfig.currencyTitle')}
                value={prefs.currency}
                onChange={(e) => change({ currency: e.target.value.toUpperCase() })}
                className="field"
              />
            </label>
          </div>
          {prefs.min_salary > 0 && (
            <p className="text-muted mt-1.5 text-sm tabular-nums">
              {t('searchConfig.monthlyEquivalent', {
                amount: formatNumber(Math.round(prefs.min_salary / 12)),
                currency: prefs.currency,
              })}
            </p>
          )}
          <label className="mt-2.5 flex cursor-pointer items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={prefs.accept_unlisted_salary}
              onChange={(e) => change({ accept_unlisted_salary: e.target.checked })}
              className="size-4"
            />
            {t('searchConfig.acceptUnlistedSalary')}
          </label>
        </div>

        <TextList
          label={t('searchConfig.preferredSkills')}
          values={prefs.preferred_technologies}
          onChange={(preferredTechnologies) => change({ preferred_technologies: preferredTechnologies })}
          example={t('searchConfig.preferredSkillsExample')}
        />
        <TextList
          label={t('searchConfig.excludedSkills')}
          values={prefs.excluded_technologies}
          onChange={(excludedTechnologies) => change({ excluded_technologies: excludedTechnologies })}
          example={t('searchConfig.excludedSkillsExample')}
        />
        <label className="block">
          <span className="label">{t('searchConfig.customFilter')}</span>
          <textarea
            rows={3}
            maxLength={1000}
            value={prefs.custom_filter}
            onChange={(e) => change({ custom_filter: e.target.value })}
            placeholder={t('searchConfig.customFilterPlaceholder')}
            aria-describedby="hint-filter"
            className="field block resize-y leading-relaxed"
          />
          <span id="hint-filter" className="text-muted mt-1.5 block text-sm">
            {t('searchConfig.customFilterHint')}
          </span>
        </label>

        <div className="grid grid-cols-3 items-end gap-3">
          {numberField('max_age_days', t('searchConfig.maxAge'), 1, 90)}
          {numberField('min_match', t('searchConfig.minMatch'), 0, 100)}
          {numberField('max_results', t('searchConfig.maxResults'), 1, 50)}
        </div>

        <div>
          <p className="label">{t('searchConfig.cvAndProfile')}</p>
          <p className="text-muted text-sm break-words">
            {primaryCv ? t('searchConfig.searchWithCv', { name: primaryCv.name }) : t('searchConfig.searchWithoutCv')}
            {hasProfile ? t('searchConfig.andProfile') : '.'}
          </p>
          <button
            type="button"
            onClick={onManage}
            className="hover:text-accent mt-1 text-sm underline underline-offset-4"
          >
            {t('searchConfig.manageCvAndProfile')}
          </button>
          <label className="mt-3 flex cursor-pointer items-start gap-2 text-sm">
            <input
              type="checkbox"
              checked={prefs.auto_compare}
              onChange={(e) => change({ auto_compare: e.target.checked })}
              className="mt-0.5 size-4 shrink-0"
            />
            {t('searchConfig.autoCompare')}
          </label>
        </div>
      </div>

      <div data-tour="search" className="border-line bg-panel sticky bottom-0 border-t p-5 sm:px-6">
        <p
          role={notice?.error ? 'alert' : 'status'}
          className={`mb-3 text-sm ${notice?.error ? 'text-danger' : 'text-muted'} empty:hidden`}
        >
          {notice?.text ?? (unsaved ? t('searchConfig.unsavedHint') : '')}
        </p>
        <label className="text-muted mb-3 flex cursor-pointer items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={initial.notify_on_search_finish}
            onChange={(e) => void toggleNotify(e.target.checked)}
            className="size-4 shrink-0"
          />
          <svg viewBox="0 0 24 24" aria-hidden className="size-4 shrink-0" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9" />
            <path d="M10.3 21a1.94 1.94 0 0 0 3.4 0" />
          </svg>
          {t('alerts.notifyOnSearchFinish')}
        </label>
        <div className="flex gap-3">
          <button
            disabled={busy || !unsaved}
            className="border-line hover:border-muted rounded-md border px-4 py-2.5 text-sm font-medium disabled:opacity-50"
          >
            {t('searchConfig.save')}
          </button>
          <button
            type="button"
            disabled={busy || searching}
            onClick={() =>
              run(async () => {
                if (unsaved) await save()
                await onSearch()
              }, null)
            }
            className="bg-accent text-background flex-1 rounded-md px-4 py-2.5 text-sm font-semibold hover:brightness-110 disabled:opacity-50"
          >
            {searching ? t('searchConfig.searching') : t('searchConfig.search')}
          </button>
        </div>
      </div>
    </form>
  )
}

const link = 'hover:text-accent block text-sm underline underline-offset-4'

/** Offers only the configured AIs; never switches the saved one on its own. */
function AiChoice({
  configured,
  selected,
  onChange,
  onGettingStarted,
}: {
  configured: Provider[] | null
  selected: Provider
  onChange: (provider: Provider) => void
  onGettingStarted: () => void
}) {
  const { t } = useI18n()
  const name = (provider: Provider) => t(`searchConfig.provider.${provider}`)
  if (!configured) return <p className="text-muted text-sm">{t('aiChoice.checking')}</p>
  if (!configured.length) {
    return (
      <div>
        <p className="label">{t('searchConfig.ai')}</p>
        <p className="text-muted text-sm">{t('aiChoice.none')}</p>
        <button type="button" onClick={onGettingStarted} className={link}>
          {t('aiChoice.noneLink')}
        </button>
      </div>
    )
  }
  const missing = !configured.includes(selected)
  return (
    <div className="space-y-2">
      {configured.length === 1 && !missing ? (
        <div>
          <p className="label">{t('searchConfig.ai')}</p>
          <p className="text-sm">{name(configured[0])}</p>
        </div>
      ) : (
        <Options
          label={t('searchConfig.ai')}
          single
          options={Object.fromEntries(configured.map((p) => [p, name(p)])) as Record<Provider, string>}
          values={missing ? [] : [selected]}
          onChange={([provider]) => onChange(provider)}
        />
      )}
      {missing && (
        <div role="alert" className="border-danger text-danger rounded-md border px-3 py-2 text-sm">
          <p>{t('aiChoice.notConfigured', { provider: name(selected) })}</p>
          <button type="button" onClick={onGettingStarted} className="mt-1 underline underline-offset-4">
            {t('aiChoice.setUpAgain', { provider: name(selected) })}
          </button>
        </div>
      )}
      {configured.length < 3 && (
        <button type="button" onClick={onGettingStarted} className={link}>
          {t('aiChoice.addAnother')}
        </button>
      )}
    </div>
  )
}
