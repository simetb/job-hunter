import { useEffect, useState } from 'react'
import {
  MAX_BATCH_JOBS,
  type ApplyPacing,
  type Cv,
  type MatchChange,
  type NewBatch,
  type NewTask,
  type Preferences,
  type Application,
  type Results as ResultsData,
  type Task,
} from '../types'
import { useI18n } from '../i18n'
import { BatchDialog } from './BatchDialog'
import { JobCard } from './JobCard'

interface Props {
  data: ResultsData
  currency: string
  hasSearched: boolean
  applications: Application[]
  cvs: Cv[]
  tasks: Task[]
  hasProfile: boolean
  prefs: Preferences
  /** Creates a batch (saving the pacing first when given); resolves to an error message, or null. */
  onStartBatch: (batch: NewBatch, pacing?: ApplyPacing | null) => Promise<string | null>
  /** Result of an improvement started to apply, to reopen the dialog where it was left. */
  draft: { job_ids: string[]; improvement?: MatchChange } | null
  onDraftUsed: () => void
  onMissingDocument: (reason: string) => void
  onTask: (task: NewTask) => void
  onImprove: (jobs: string[], apply: boolean) => Promise<boolean>
  onViewApplications: () => void
}

export function Results({
  data,
  currency,
  hasSearched,
  applications,
  cvs,
  tasks,
  hasProfile,
  prefs,
  onStartBatch,
  draft,
  onDraftUsed,
  onMissingDocument,
  onTask,
  onImprove,
  onViewApplications,
}: Props) {
  const { t, tPlural, translateServerMessage } = useI18n()
  const [match, setMatch] = useState(0)
  const [salary, setSalary] = useState('')
  const [withoutSalary, setWithoutSalary] = useState(true)

  const [selection, setSelection] = useState<ReadonlySet<string>>(new Set())
  const [choosingCv, setChoosingCv] = useState(false)

  const visible = data.jobs.filter((o) => {
    if (o.match < match) return false
    const max = o.max_salary ?? o.min_salary
    return max === null ? withoutSalary : max >= Number(salary)
  })

  // Skipped jobs come back to the results: they do not count as applied.
  const ongoing = applications.filter((p) => p.status !== 'skipped')
  // Only those that are visible and have no application yet count.
  const available = visible.filter((o) => !ongoing.some((p) => p.id === o.key))
  const chosen = available.filter((o) => selection.has(o.key))
  // After improving the match, the dialog reopens with the same jobs, at the second step.
  const resumed = draft ? data.jobs.filter((o) => draft.job_ids.includes(o.key)) : []
  // Nothing to resume if those jobs are no longer in the results.
  useEffect(() => {
    if (draft && !resumed.length) onDraftUsed()
  }, [draft, resumed.length, onDraftUsed])
  const all = available.length > 0 && chosen.length === available.length

  const select = (id: string, checked: boolean) =>
    setSelection((current) => {
      const fresh = new Set(current)
      if (checked) fresh.add(id)
      else fresh.delete(id)
      return fresh
    })

  return (
    <section aria-label={t('results.aria')}>
      {data.error && (
        <p role="alert" className="text-danger mt-4 text-sm">
          {translateServerMessage(data.error)}
        </p>
      )}
      {data.discarded.length > 0 && (
        <p className="text-danger mt-4 text-sm">
          {tPlural('results.discarded', data.discarded.length)}
        </p>
      )}

      {data.applied > 0 && (
        <p className="text-muted mt-4 text-sm">
          {tPlural('results.appliedHidden', data.applied)}{' '}
          <button onClick={onViewApplications} className="hover:text-accent underline underline-offset-4">
            {t('results.viewApplications')}
          </button>
        </p>
      )}

      {data.jobs.length > 0 ? (
        <>
          <div className="border-line mt-4 flex flex-wrap items-center gap-x-8 gap-y-3 border-b pb-5 text-sm">
            <label className="flex items-center gap-3">
              {t('results.matchFrom')}
              <input
                type="range"
                min={0}
                max={100}
                step={5}
                value={match}
                onChange={(e) => setMatch(e.target.valueAsNumber)}
                className="w-28"
              />
              <span className="w-10 tabular-nums">{match}%</span>
            </label>
            <label className="flex items-center gap-3">
              {t('results.salaryFrom')}
              <input
                type="number"
                min={0}
                step={1000}
                value={salary}
                placeholder="0"
                onChange={(e) => setSalary(e.target.value)}
                className="field !w-28 !py-1.5 tabular-nums"
              />
            </label>
            <label className="flex cursor-pointer items-center gap-2">
              <input
                type="checkbox"
                checked={withoutSalary}
                onChange={(e) => setWithoutSalary(e.target.checked)}
                className="size-4"
              />
              {t('results.includeNoSalary')}
            </label>
            <p className="text-muted tabular-nums sm:ml-auto">
              {t('results.visibleOfTotal', { visible: visible.length, total: data.jobs.length })}
            </p>
          </div>

          {available.length > 0 && (
            <div className="border-line bg-background sticky top-0 z-10 flex flex-wrap items-center gap-x-6 gap-y-2 border-b py-3 text-sm">
              <label className="flex cursor-pointer items-center gap-2">
                <input
                  type="checkbox"
                  ref={(checkbox) => {
                    if (checkbox) checkbox.indeterminate = chosen.length > 0 && !all
                  }}
                  checked={all}
                  onChange={() => setSelection(new Set(all ? [] : available.map((o) => o.key)))}
                  className="size-4"
                />
                {t('results.selectAll')}
              </label>
              <p className="text-muted min-w-0 flex-1 basis-64">
                {chosen.length > MAX_BATCH_JOBS
                  ? t('batch.tooManyJobs', { max: MAX_BATCH_JOBS })
                  : chosen.length
                  ? t('results.selectedHint')
                  : t('results.selectHint')}
              </p>
              <button
                disabled={!chosen.length || chosen.length > MAX_BATCH_JOBS}
                onClick={() =>
                  cvs.length || hasProfile
                    ? setChoosingCv(true)
                    : onMissingDocument(t('results.missingDocument'))
                }
                className="button button-accent"
              >
                {chosen.length ? tPlural('results.applyMany', chosen.length) : t('results.applySeveral')}
              </button>
            </div>
          )}

          {choosingCv && (
            <BatchDialog
              jobs={chosen}
              tasks={tasks}
              cvs={cvs}
              hasProfile={hasProfile}
              prefs={prefs}
              onCancel={() => setChoosingCv(false)}
              onImprove={async (ids) => {
                const started = await onImprove(ids, true)
                if (started) setChoosingCv(false)
                return started
              }}
              onStart={onStartBatch}
            />
          )}
          {draft && resumed.length > 0 && (
            <BatchDialog
              jobs={resumed}
              tasks={tasks}
              cvs={cvs}
              hasProfile={hasProfile}
              prefs={prefs}
              improvement={draft.improvement}
              initialStep={draft.improvement ? 'how' : 'match'}
              onCancel={onDraftUsed}
              onImprove={async (ids) => onImprove(ids, true)}
              onStart={async (batch, pacing) => {
                const failure = await onStartBatch(batch, pacing)
                if (!failure) onDraftUsed()
                return failure
              }}
            />
          )}

          {visible.length > 0 ? (
            <ul className="divide-line divide-y">
              {visible.map((job) => (
                <JobCard
                  key={job.id}
                  job={job}
                  currency={currency}
                  application={ongoing.find((p) => p.id === job.key)}
                  prefs={prefs}
                  selected={selection.has(job.key)}
                  onSelect={(checked) => select(job.key, checked)}
                  cvs={cvs}
                  tasks={tasks.filter((task) => task.job_id === job.key)}
                  hasProfile={hasProfile}
                  onStartBatch={onStartBatch}
                  onMissingDocument={onMissingDocument}
                  onTask={onTask}
                  onImprove={() => onImprove([job.key], false)}
                  onViewApplications={onViewApplications}
                />
              ))}
            </ul>
          ) : (
            <p className="text-muted py-10 text-sm">{t('results.noMatches')}</p>
          )}
        </>
      ) : (
        !data.error && (
          <div className="mt-10 flex flex-col items-center gap-5 text-center">
            <img src="/mascot.png" alt="" width={320} height={320} className="size-32" />
            <p className="text-muted max-w-prose text-sm leading-relaxed">
              {data.applied > 0
                ? t('results.allApplied')
                : hasSearched
                  ? t('results.noneFound')
                  : t('results.empty')}
            </p>
          </div>
        )
      )}
    </section>
  )
}
