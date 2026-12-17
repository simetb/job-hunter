import { useCallback, useEffect, useState } from 'react'
import { api, errorMessage } from './api'
import { adoptServerLanguage, useI18n, type TranslationKey } from './i18n'
import { Settings } from './components/Settings'
import { AiConnection } from './components/AiConnection'
import { SearchConfig } from './components/SearchConfig'
import { Companies } from './components/Companies'
import { Evaluate } from './components/Evaluate'
import { Documents } from './components/Documents'
import { Improvement } from './components/Improvement'
import { Browser } from './components/Browser'
import { GettingStarted } from './components/GettingStarted'
import { Progress } from './components/Progress'
import { Applications } from './components/Applications'
import { Results } from './components/Results'
import {
  isInPreparation,
  isSearchActive,
  isTaskActive,
  type Cv,
  type SearchState,
  type ManualStatus,
  type NewTask,
  type BatchOptions,
  type JobCvPair,
  type Template,
  type Preferences,
  type Application,
  type Results as ResultsData,
  type Task,
} from './types'

const VIEWS = {
  start: 'app.view.start',
  results: 'app.view.results',
  evaluate: 'app.view.evaluate',
  improvement: 'app.view.improvement',
  applications: 'app.view.applications',
  documents: 'app.view.documents',
  settings: 'app.view.settings',
} as const satisfies Record<string, TranslationKey>

export default function App() {
  // Subscribes the whole tree to language changes, so formatters and translations stay current.
  const { t } = useI18n()
  const [prefs, setPrefs] = useState<Preferences | null>(null)
  const [status, setStatus] = useState<SearchState | null>(null)
  const [results, setResults] = useState<ResultsData | null>(null)
  const [applications, setApplications] = useState<Application[]>([])
  const [cvs, setCvs] = useState<Cv[]>([])
  const [tasks, setTasks] = useState<Task[]>([])
  const [profile, setProfile] = useState<string | null>(null)
  const [template, setTemplate] = useState<Template | null>(null)
  const [view, setView] = useState<keyof typeof VIEWS>('results')
  const [error, setError] = useState<string | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)

  const active = isSearchActive(status?.search)
  const fast = active || applications.some(isInPreparation) || tasks.some(isTaskActive)

  const act = <T,>(request: Promise<T>, apply: (data: T) => void) => {
    setActionError(null)
    return request.then(
      (data) => {
        apply(data)
        return true
      },
      (e) => {
        setActionError(errorMessage(e))
        return false
      },
    )
  }
  const prepare = (id: string, cv: string) => act(api.prepareApplication(id, cv), setApplications)
  const prepareApplications = async (chosen: JobCvPair[], options: BatchOptions) => {
    const created = await act(api.prepareApplications(chosen, options), setApplications)
    if (created) setView('applications')
    return created
  }
  const change = (id: string, next: ManualStatus) => act(api.setApplicationStatus(id, next), setApplications)
  const createTask = (task: NewTask) => act(api.createTask(task), setTasks)

  const scan = tasks.find((t) => t.type === 'portals')
  const companyScan = tasks.find((t) => t.type === 'companies')
  const evaluations = tasks.filter((t) => t.type === 'evaluation')

  const improvement = tasks.find((t) => t.type === 'improvement')

  const goTo = (fresh: keyof typeof VIEWS) => {
    setActionError(null)
    setView(fresh)
  }
  /** Goes to where the needed document is uploaded and explains why. */
  const requestDocument = (reason: string) => {
    goTo('documents')
    setActionError(reason)
  }
  const improve = async (jobs: string[], apply: boolean, requireApproval: boolean) => {
    if (improvement) {
      goTo('improvement')
      const same = jobs.length === 1 && improvement.jobs.some((o) => o.job_id === jobs[0])
      if (!same) setActionError(t('app.finishImprovementFirst'))
      return false
    }
    const created = await act(api.improve(jobs, apply, requireApproval), setTasks)
    if (created) setView('improvement')
    return created
  }
  const count = {
    start: null,
    results: results?.jobs.length ?? 0,
    evaluate: evaluations.length,
    improvement: null,
    applications: applications.length,
    documents: cvs.length,
    settings: null,
  }

  const prepared = !!prefs?.job_titles.length && !!prefs.locations.length && (!!profile || cvs.length > 0)
  // The improvement tab only exists while there is one; the getting-started tab, until completed or if opened.
  const tabs = (Object.keys(VIEWS) as (keyof typeof VIEWS)[]).filter(
    (v) => (v !== 'improvement' || improvement) && (v !== 'start' || view === 'start' || (prefs && profile !== null && !prepared)),
  )

  const loadPreferences = useCallback(
    () =>
      api.preferences().then(
        (added) => {
          setPrefs(added)
          adoptServerLanguage(added.language)
          if (!added.job_titles.length) setView('start') // fresh install
        },
        (e) => setError(errorMessage(e)),
      ),
    [],
  )
  useEffect(() => void loadPreferences(), [loadPreferences])
  useEffect(() => void api.profile().then(setProfile, (e) => setError(errorMessage(e))), [])

  useEffect(() => void api.template().then(setTemplate, (e) => setError(errorMessage(e))), [])

  // Status: every second while work is running, every five when idle.
  useEffect(() => {
    let current = true
    const poll = () =>
      Promise.all([api.searchState(), api.applications(), api.cvs(), api.tasks()]).then(
        ([next, added, newCvs, newTasks]) => {
          if (!current) return
          setStatus(next)
          setApplications(added)
          setCvs(newCvs)
          setTasks(newTasks)
          setError(null)
        },
        (e) => current && setError(errorMessage(e)),
      )
    poll()
    const timer = setInterval(poll, fast ? 1000 : 5000)
    return () => {
      current = false
      clearInterval(timer)
    }
  }, [fast])

  // Results: on page load, when a search finishes and when applications change, since they hide jobs.
  const finished = status?.search?.finished
  const withApplication = applications.map((p) => p.id).join()
  useEffect(() => {
    api.results().then(setResults, (e) => setError(errorMessage(e)))
  }, [finished, withApplication])

  return (
    <div className="lg:grid lg:h-dvh lg:grid-cols-[25rem_1fr]">
      <aside className="border-line bg-panel lg:min-h-0 lg:border-r">
        {prefs ? (
          <SearchConfig
            initial={prefs}
            searching={active}
            primaryCv={cvs.find((c) => c.primary)}
            hasProfile={!!profile}
            onManage={() => goTo('documents')}
            onSettings={() => goTo('settings')}
            onRecommend={async () => {
              goTo('settings')
              if (!isTaskActive(scan)) await createTask({ type: 'portals' })
            }}
            onRecommendCompanies={async () => {
              goTo('settings')
              if (!isTaskActive(companyScan)) await createTask({ type: 'companies' })
            }}
            onSaved={setPrefs}
            onSearch={async () => setStatus(await api.startSearch())}
          />
        ) : (
          <div className="text-muted p-6 text-sm">
            <p>{error ?? t('app.loadingPreferences')}</p>
            {error && (
              <button onClick={loadPreferences} className="text-accent mt-3 underline">
                {t('app.retry')}
              </button>
            )}
          </div>
        )}
      </aside>

      {/* relative: without it, sr-only elements stretch the page beyond the panel. */}
      <main className="relative lg:min-h-0 lg:overflow-y-auto">
        <div className="mx-auto max-w-4xl space-y-8 p-5 sm:p-8">
          {error && prefs && (
            <p role="alert" className="border-danger text-danger rounded-md border px-4 py-3 text-sm">
              {error}
            </p>
          )}
          {status && <Progress status={status} />}

          <nav aria-label={t('app.sections')} className="border-line flex flex-wrap gap-x-6 border-b">
            {tabs.map((v) => (
              <button
                key={v}
                aria-current={view === v ? 'page' : undefined}
                onClick={() => goTo(v)}
                className="text-muted hover:text-foreground aria-[current]:border-accent aria-[current]:text-foreground -mb-px border-b-2 border-transparent pb-3 text-lg font-semibold"
              >
                {t(VIEWS[v])}
                {count[v] !== null && (
                  <span className="text-muted ml-2 text-sm font-normal tabular-nums">{count[v]}</span>
                )}
              </button>
            ))}
          </nav>

          {actionError && (
            <p role="alert" className="text-danger text-sm">
              {actionError}
            </p>
          )}

          {view === 'start' && prefs && profile !== null && (
            <GettingStarted
              prefs={prefs}
              tasks={tasks}
              hasProfile={!!profile}
              totalCvs={cvs.length}
              onTask={createTask}
              onProvider={(provider) => act(api.saveProvider(provider), setPrefs)}
              onDocuments={() => goTo('documents')}
              onResults={() => goTo('results')}
            />
          )}
          {view === 'documents' && profile !== null && (
            <Documents
              cvs={cvs}
              tasks={tasks}
              profile={profile}
              template={template}
              onTemplate={(file) => act(api.uploadTemplate(file), setTemplate)}
              onRemoveTemplate={() => act(api.removeTemplate(), () => setTemplate(null))}
              onProfile={(text) => act(api.saveProfile(text), setProfile)}
              onProfileFromCv={async (file) => {
                let next = ''
                // The most recently added CV is first in the list.
                const uploaded = await act(api.uploadCv(file), (list) => {
                  setCvs(list)
                  next = list[0].id
                })
                return uploaded && createTask({ type: 'profile', cv_id: next })
              }}
              onSaveDraft={() =>
                act(api.saveDraft(), (next) => {
                  setProfile(next)
                  setTasks((existing) => existing.filter((t) => t.type !== 'profile'))
                })
              }
              onDiscardDraft={() => act(api.discardDraft(), setTasks)}
              onUpload={(file) => act(api.uploadCv(file), setCvs)}
              onPrimary={(id) => act(api.makePrimary(id), setCvs)}
              onRemove={(id) => act(api.removeCv(id), setCvs)}
              onTask={createTask}
              onSaveInterview={() =>
                act(api.saveInterview(), (next) => {
                  setProfile(next)
                  setTasks((existing) => existing.filter((t) => t.type !== 'interview'))
                })
              }
              onDiscardInterview={() => act(api.discardInterview(), setTasks)}
            />
          )}
          {view === 'settings' && prefs && (
            <div className="space-y-14">
              <section aria-labelledby="heading-ai" className="space-y-3">
                <h2 id="heading-ai" className="font-semibold">
                  {t('app.externalAi')}
                </h2>
                <AiConnection tasks={tasks} onTask={createTask} />
              </section>
              <Settings
                prefs={prefs}
                scan={scan}
                onPortals={(portals) => act(api.savePortals(portals), setPrefs)}
                onRecommend={() => createTask({ type: 'portals' })}
              />
              <Companies
                prefs={prefs}
                scan={companyScan}
                onCompanies={(companies) => act(api.saveCompanies(companies), setPrefs)}
                onRecommend={() => createTask({ type: 'companies' })}
              />
              <Browser />
              <section aria-labelledby="heading-installation" className="space-y-3">
                <h2 id="heading-installation" className="font-semibold">
                  {t('app.installation')}
                </h2>
                <p className="text-muted max-w-prose text-sm leading-relaxed">
                  {t('app.installationHelp')}
                </p>
                <button onClick={() => goTo('start')} className="button">
                  {t('app.checkInstallation')}
                </button>
              </section>
            </div>
          )}
          {view === 'improvement' &&
            (improvement ? (
              <Improvement
                task={improvement}
                tasks={tasks}
                onAnswer={(answers) => createTask({ type: 'improvement', answers })}
                onFinish={(jobs) =>
                  act(api.finishImprovement(jobs), (result) => {
                    setProfile(result.profile)
                    setTasks(result.tasks)
                    setApplications(result.applications)
                    const inResults = results?.jobs.some((o) => jobs.includes(o.key))
                    setView(
                      !jobs.length ? 'documents' : improvement.apply ? 'applications' : inResults ? 'results' : 'evaluate',
                    )
                  })
                }
                onDiscard={() =>
                  act(api.discardImprovement(), (added) => {
                    setTasks(added)
                    setView('results')
                  })
                }
              />
            ) : (
              <p className="text-muted text-sm">{t('app.noImprovement')}</p>
            ))}
          {view === 'evaluate' && (
            <Evaluate
              evaluations={evaluations}
              currency={prefs?.currency ?? 'EUR'}
              applications={applications}
              cvs={cvs}
              tasks={tasks}
              hasProfile={!!profile}
              onPrepare={prepare}
              onMissingDocument={requestDocument}
              onTask={createTask}
              onImprove={improve}
              onRemove={(id) => act(api.removeEvaluation(id), setTasks)}
              onViewApplications={() => goTo('applications')}
            />
          )}
          {view === 'applications' && (
            <Applications
              applications={applications}
              cvs={cvs}
              currency={prefs?.currency ?? 'EUR'}
              onPrepare={prepare}
              onSetStatus={change}
              onApprove={(approved) => act(api.approveCvs(approved), setApplications)}
              onRemoveFromQueue={(id) => act(api.removeFromQueue(id), setApplications)}
            />
          )}
          {view === 'results' && results && (
            <Results
              data={results}
              currency={prefs?.currency ?? 'EUR'}
              hasSearched={status?.search?.status === 'completed'}
              applications={applications}
              cvs={cvs}
              tasks={tasks}
              hasProfile={!!profile}
              onPrepare={prepare}
              onPrepareMany={prepareApplications}
              onMissingDocument={requestDocument}
              onTask={createTask}
              onImprove={improve}
              onViewApplications={() => goTo('applications')}
            />
          )}
        </div>
      </main>
    </div>
  )
}
