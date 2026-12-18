import { useState } from 'react'
import {
  LOW_MATCH,
  isTaskActive,
  type Cv,
  type NewBatch,
  type NewTask,
  type Job,
  type Application,
  type Preferences,
  type Task,
} from '../types'
import { format, t, useI18n } from '../i18n'
import { JobAnalysis } from './JobAnalysis'
import { HowToApply } from './HowToApply'
import { TaskStatus } from './TaskStatus'
import { SingleApplyDialog } from './SingleApplyDialog'

export function formatSalary({ min_salary: min, max_salary: max }: Job, currency: string) {
  const amount = (n: number) =>
    format.currency(n, currency)
  if (min !== null && max !== null) return min === max ? amount(min) : t('jobCard.salaryRange', { min: amount(min), max: amount(max) })
  if (min !== null) return t('jobCard.salaryFrom', { amount: amount(min) })
  if (max !== null) return t('jobCard.salaryUpTo', { amount: amount(max) })
  return t('jobCard.salaryUnknown')
}

function formatDate(date: string | null) {
  if (!date) return t('jobCard.dateUnconfirmed')
  const [a, m, d] = date.split('-').map(Number)
  return t('jobCard.posted', { date: format.date(new Date(a, m - 1, d), { day: 'numeric', month: 'long' }) })
}

interface Props {
  job: Job
  currency: string
  application: Application | undefined
  prefs: Preferences
  /** Without `onSelect`, the card cannot be selected. */
  selected?: boolean
  cvs: Cv[]
  /** Only the ones for this job. */
  tasks: Task[]
  hasProfile: boolean
  onSelect?: (selected: boolean) => void
  /** Creates the batch of one job; resolves to an error message, or null when it was created. */
  onStartBatch: (batch: NewBatch) => Promise<string | null>
  /** Leads to uploading what is missing, with the reason. */
  onMissingDocument: (reason: string) => void
  onTask: (task: NewTask) => void
  onImprove: () => void
  onViewApplications: () => void
}

export function JobCard({
  job,
  currency,
  application,
  prefs,
  selected,
  cvs,
  tasks,
  hasProfile,
  onSelect,
  onStartBatch,
  onMissingDocument,
  onTask,
  onImprove,
  onViewApplications,
}: Props) {
  const { t } = useI18n()
  const [applying, setApplying] = useState(false)
  const id = job.key
  const isPost = job.type === 'post'
  const analysis = tasks.find((task) => task.type === 'analysis')
  const generation = tasks.find((task) => task.type === 'cv')

  // The reference is the profile; without it, the best-fitting CV.
  const analyzed = analysis?.result?.profile_match ?? analysis?.result?.cvs[0]?.match
  const low = Math.min(job.match, analyzed ?? 100) < LOW_MATCH
  const analysisAction = analysis?.result
    ? t('jobCard.analysisRepeat')
    : low
      ? t('jobCard.analysisGaps')
      : t('jobCard.analysisCompare')
  return (
    <li className="grid gap-x-6 gap-y-3 py-6 sm:grid-cols-[4.5rem_1fr]">
      <div>
        <p className="text-accent text-2xl font-semibold tabular-nums">{job.match}%</p>
        <p className="sr-only">{t('jobCard.matchSr')}</p>
        <div aria-hidden className="bg-line mt-1.5 h-1 w-16 rounded-full">
          <div className="bg-accent h-full rounded-full" style={{ width: `${job.match}%` }} />
        </div>
        {!application && onSelect && (
          <label className="mt-3 flex w-fit cursor-pointer items-center gap-2 py-1 text-sm">
            <input
              type="checkbox"
              checked={!!selected}
              onChange={(e) => onSelect(e.target.checked)}
              aria-label={t('jobCard.selectLabel', { title: job.title, company: job.company })}
              className="size-4"
            />
            {t('jobCard.select')}
          </label>
        )}
      </div>

      <div className="min-w-0 space-y-3">
        <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-2">
          <div className="min-w-0">
            <h3 className="font-semibold text-pretty">{job.title}</h3>
            <p className="text-sm">{job.company}</p>
          </div>
          <a
            href={job.url}
            target="_blank"
            rel="noopener noreferrer"
            className="text-accent shrink-0 text-sm font-medium underline-offset-4 hover:underline"
          >
            {t(isPost ? 'jobCard.viewPostIn' : 'jobCard.viewIn', { portal: job.portal })}
          </a>
        </div>

        <ul className="text-muted flex flex-wrap gap-x-5 gap-y-1 text-sm">
          <li className="text-foreground tabular-nums">{formatSalary(job, currency)}</li>
          {isPost && <li className="text-accent">{t('jobCard.post')}</li>}
          <li>{job.location}</li>
          <li>{job.work_mode ? t(`searchConfig.workMode.${job.work_mode}`) : t('jobCard.workModeUnknown')}</li>
          <li>{formatDate(job.posted_date)}</li>
        </ul>

        {job.match_reason && (
          <p className="max-w-prose text-sm leading-relaxed text-pretty">{job.match_reason}</p>
        )}

        {job.missing_requirements.length > 0 && (
          <p className="text-muted max-w-prose text-sm leading-relaxed">
            {t('jobCard.missingRequirements', { list: job.missing_requirements.join('; ') })}
          </p>
        )}

        {job.technologies.length > 0 && (
          <ul aria-label={t('jobCard.skills')} className="flex flex-wrap gap-1.5">
            {job.technologies.map((technology) => (
              <li key={technology} className="bg-field rounded px-2 py-0.5 text-xs">
                {technology}
              </li>
            ))}
          </ul>
        )}

        {isPost && <HowToApply text={job.how_to_apply} />}

        {analysis?.result && <JobAnalysis analysis={analysis.result} low={low} />}

        <div className="flex flex-wrap items-center gap-2 pt-1 text-sm">
          <button
            onClick={() =>
              hasProfile || cvs.length
                ? onTask({ type: 'analysis', job_id: id })
                : onMissingDocument(t('jobCard.analysisNeedsProfile'))
            }
            disabled={isTaskActive(analysis)}
            className={`button ${low && !analysis?.result ? 'button-accent' : ''}`}
          >
            {analysisAction}
          </button>
          <button
            onClick={() =>
              hasProfile
                ? onTask({ type: 'cv', job_id: id })
                : onMissingDocument(t('jobCard.cvNeedsProfile'))
            }
            disabled={isTaskActive(generation)}
            className="button"
          >
            {cvs.some((c) => c.job_id === id) ? t('jobCard.createAnotherCv') : t('jobCard.createCv')}
          </button>
          <button
            onClick={() =>
              hasProfile
                ? onImprove()
                : onMissingDocument(t('jobCard.improveNeedsProfile'))
            }
            className="button"
          >
            {t('jobCard.improve')}
          </button>
        </div>
        {analysis && <TaskStatus task={analysis} text={t('jobCard.analysing')} />}
        {generation && <TaskStatus task={generation} text={t('jobCard.creatingCv')} />}

        <div className="flex flex-wrap items-center gap-x-3 gap-y-2 text-sm">
          {application ? (
            <button onClick={onViewApplications} className="hover:text-accent underline underline-offset-4">
              {t('jobCard.application', { status: t(`jobCard.status.${application.status}`) })}
            </button>
          ) : (
            <>
              <button
                onClick={() => (cvs.length || hasProfile ? setApplying(true) : onMissingDocument(t('jobCard.applyNeedsCv')))}
                className="button"
              >
                {t('jobCard.apply')}
              </button>
              <span className="text-muted">
                {isPost ? t('jobCard.applyPostHint') : t('jobCard.applyJobHint', { portal: job.portal })}
              </span>
            </>
          )}
        </div>
        {applying && (
          <SingleApplyDialog
            job={job}
            cvs={cvs}
            hasProfile={hasProfile}
            prefs={prefs}
            onCancel={() => setApplying(false)}
            onStart={onStartBatch}
          />
        )}
      </div>
    </li>
  )
}
