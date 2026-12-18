import { useState } from 'react'
import {
  isBatchActive,
  type Application,
  type ApplicationStatus,
  type Batch,
  type Cv,
  type ManualStatus,
  type NewBatch,
  type Preferences,
  type Task,
  type Job,
} from '../types'
import { Collapsible } from './Collapsible'
import { ChooseChromeNotice } from './ChooseChromeNotice'
import { AttentionCard } from './AttentionCard'
import { BatchPanel, type ApplyActions } from './BatchPanel'
import { SingleApplyDialog } from './SingleApplyDialog'
import { formatSalary } from './JobCard'
import { format, useI18n } from '../i18n'

interface Props {
  applications: Application[]
  batches: Batch[]
  cvs: Cv[]
  tasks: Task[]
  hasProfile: boolean
  prefs: Preferences
  currency: string
  actions: ApplyActions
  /** Creates a batch; resolves to an error message, or null when it was created. */
  onStartBatch: (batch: NewBatch) => Promise<string | null>
}

const STAGES = ['submitted', 'interview', 'offer'] as const
const MANUAL: ManualStatus[] = ['submitted', 'interview', 'offer', 'rejected']
const IN_PROGRESS: ApplicationStatus[] = ['creating_cv', 'awaiting_review', 'queued', 'applying']
const NOT_STARTED: ApplicationStatus[] = ['creating_cv', 'awaiting_review', 'queued']
const DISMISSED = 'job-hunter:dismissed-batch'

const shortDate = (date: string) => format.date(date, { day: 'numeric', month: 'short' })

/** Furthest stage; a rejected application keeps the one it reached. */
function stageReached({ status, history }: Application) {
  if (status !== 'rejected') return STAGES.indexOf(status as (typeof STAGES)[number])
  const previous = history.findLast((h) => h.status !== 'rejected')?.status
  return Math.max(0, STAGES.indexOf(previous as (typeof STAGES)[number]))
}

function Stages({ application }: { application: Application }) {
  const { t } = useI18n()
  const reached = stageReached(application)
  return (
    <ol aria-label={t('applications.progress')} className="grid grid-cols-3 gap-2">
      {STAGES.map((stage, i) => {
        const date = application.history.findLast((h) => h.status === stage)?.date
        const done = i <= reached
        return (
          <li key={stage} aria-current={i === reached ? 'step' : undefined} className="text-xs">
            <div className={`mb-1.5 h-1 rounded-full ${done ? 'bg-accent' : 'bg-line'}`} />
            <p className={done ? '' : 'text-muted'}>{t(`applications.stage.${stage}`)}</p>
            {done && date && <p className="text-muted">{shortDate(date)}</p>}
          </li>
        )
      })}
    </ol>
  )
}

interface RowProps {
  application: Application
  batch: Batch | undefined
  /** The attention card is already shown in the batch panel. */
  inPanel: boolean
  cvs: Cv[]
  currency: string
  actions: ApplyActions
  onApplyAgain: (job: Job, cv: string | null) => void
}

function Row({ application, batch, inPanel, cvs, currency, actions, onApplyAgain }: RowProps) {
  const { t, translateServerMessage } = useI18n()
  const { id, job, status, summary, logs, submission } = application
  const manual = MANUAL.includes(status as ManualStatus)
  const busy = status === 'applying'
  const active = !!batch && isBatchActive(batch)
  const failure = status === 'needs_attention' || status === 'rejected'

  return (
    <li className="space-y-4 py-6">
      <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-2">
        <div className="min-w-0">
          <h3 className="font-semibold text-pretty">{job.title}</h3>
          <p className="text-sm">
            {job.company}
            <span className="text-muted ml-4">{formatSalary(job, currency)}</span>
          </p>
          {application.cv && <p className="text-muted text-sm break-words">{t('applications.cv', { name: application.cv.name })}</p>}
        </div>
        <p role="status" className={`text-sm font-medium ${failure ? 'text-danger' : 'text-accent'}`}>
          {t(`applicationStatus.${status}`)}
        </p>
      </div>

      {manual && <Stages application={application} />}

      {submission && (
        <div className="max-w-prose space-y-1 text-sm leading-relaxed">
          <p>
            {t(submission.by === 'agent' ? 'batch.submission.byAgent' : 'batch.submission.byPerson', {
              date: format.dateTime(submission.at),
            })}
          </p>
          {submission.evidence && (
            <blockquote className="border-line text-muted border-l-2 pl-3 break-words">
              {submission.evidence}
              {submission.url && (
                <>
                  {' '}
                  <a href={submission.url} target="_blank" rel="noopener noreferrer" className="text-accent underline-offset-4 hover:underline">
                    {t('batch.submission.page')}
                  </a>
                </>
              )}
            </blockquote>
          )}
        </div>
      )}

      {busy && <ChooseChromeNotice logs={logs} />}
      {!manual && summary && <p className="max-w-prose text-sm leading-relaxed">{translateServerMessage(summary)}</p>}

      {status === 'needs_attention' &&
        (inPanel ? (
          <p className="text-muted text-sm">{t('batch.attention.inPanel')}</p>
        ) : (
          <AttentionCard application={application} batch={batch} cvs={cvs} actions={actions} />
        ))}

      <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-sm">
        {manual && (
          <label className="flex items-center gap-2">
            {t('applications.progress')}
            <select
              value={status}
              onChange={(e) => actions.setStatus(id, e.target.value as ManualStatus)}
              className="field !w-auto !py-1.5"
            >
              {MANUAL.map((m) => (
                <option key={m} value={m}>
                  {t(`applicationStatus.${m}`)}
                </option>
              ))}
            </select>
          </label>
        )}
        {active && NOT_STARTED.includes(status) && (
          <button
            onClick={() => actions.skip(id)}
            aria-label={t('batch.row.skipLabel', { title: job.title })}
            className="text-muted hover:text-foreground underline underline-offset-4"
          >
            {t('batch.row.skip')}
          </button>
        )}
        {status === 'skipped' && (
          <>
            <button
              onClick={() => onApplyAgain(job, application.cv?.id ?? null)}
              className="button"
            >
              {t('batch.row.applyAgain')}
            </button>
            <button
              onClick={() => actions.remove(id)}
              aria-label={t('batch.row.removeLabel', { title: job.title })}
              className="text-muted hover:text-danger underline underline-offset-4"
            >
              {t('batch.row.remove')}
            </button>
          </>
        )}
        {status === 'needs_attention' && !active && job.type !== 'post' && application.attention?.reason !== 'already_applied' && (
          <button onClick={() => onApplyAgain(job, application.cv?.id ?? null)} className="button">
            {t('batch.row.applyAgain')}
          </button>
        )}
        <a
          href={job.url}
          target="_blank"
          rel="noopener noreferrer"
          className="text-accent underline-offset-4 hover:underline"
        >
          {t(job.type === 'post' ? 'applications.viewPost' : 'applications.viewJob', { portal: job.portal })}
        </a>
      </div>

      {logs.length > 0 && !manual && (
        <details open={busy}>
          <summary className="text-muted hover:text-foreground text-sm">{t('applications.log', { count: logs.length })}</summary>
          <pre
            tabIndex={0}
            className="text-muted bg-panel mt-2 max-h-56 overflow-y-auto rounded-md p-4 font-mono text-xs leading-relaxed break-words whitespace-pre-wrap"
          >
            {logs.map(translateServerMessage).join('\n')}
          </pre>
        </details>
      )}
    </li>
  )
}

export function Applications({ applications, batches, cvs, tasks, hasProfile, prefs, currency, actions, onStartBatch }: Props) {
  const { t } = useI18n()
  const [dismissed, setDismissed] = useState(() => localStorage.getItem(DISMISSED))
  const [again, setAgain] = useState<{ job: Job; cv: string | null } | null>(null)

  const activeBatch = batches.find(isBatchActive)
  // Batches come newest first: the latest finished one stays visible until dismissed.
  const finished = !activeBatch ? batches.find((b) => !isBatchActive(b) && b.id !== dismissed) : undefined
  const panelBatch = activeBatch ?? finished
  const panelBlocked =
    panelBatch?.status === 'paused' && panelBatch.pause_reason === 'needs_attention'
      ? applications.find((a) => a.batch_id === panelBatch.id && a.status === 'needs_attention')?.id
      : undefined

  if (!applications.length && !panelBatch) {
    return (
      <p className="text-muted max-w-prose text-sm leading-relaxed">
        {t('applications.empty')}
      </p>
    )
  }

  const count = (...statuses: ApplicationStatus[]) => applications.filter((p) => statuses.includes(p.status)).length
  const groups = [
    ['inProgress', t('batch.group.inProgress'), IN_PROGRESS],
    ['needsAttention', t('batch.group.needsAttention'), ['needs_attention']],
    ['skipped', t('batch.group.skipped'), ['skipped']],
    ['submitted', t('applications.count.submitted'), ['submitted']],
    ['interview', t('applications.count.interview'), ['interview']],
    ['offer', t('applications.count.offer'), ['offer']],
    ['rejected', t('applications.count.rejected'), ['rejected']],
  ] as const

  return (
    <section aria-label={t('applications.section')} className="space-y-6">
      {panelBatch && (
        <BatchPanel
          batch={panelBatch}
          applications={applications}
          cvs={cvs}
          tasks={tasks}
          hasProfile={hasProfile}
          prefs={prefs}
          actions={actions}
          onDismiss={
            activeBatch
              ? undefined
              : () => {
                  localStorage.setItem(DISMISSED, panelBatch.id)
                  setDismissed(panelBatch.id)
                }
          }
        />
      )}
      <div>
        <dl className="border-line flex flex-wrap gap-x-8 gap-y-3 border-b pb-5 text-sm">
          {groups.map(([key, name, statuses]) => (
            <div key={key} className="flex items-baseline gap-2">
              <dt className="text-muted">{name}</dt>
              <dd className="font-semibold tabular-nums">{count(...statuses)}</dd>
            </div>
          ))}
        </dl>
        {groups.map(([key, title, statuses]) => {
          const items = applications.filter((p) => (statuses as readonly string[]).includes(p.status))
          if (!items.length) return null
          return (
            <Collapsible key={key} id={`applications.${key}`} title={title} count={items.length} className="border-line border-b py-3">
              <ul className="divide-line divide-y">
                {items.map((p) => (
                  <Row
                    key={p.id}
                    application={p}
                    batch={batches.find((b) => b.id === p.batch_id)}
                    inPanel={p.id === panelBlocked}
                    cvs={cvs}
                    currency={currency}
                    actions={actions}
                    onApplyAgain={(job, cv) => setAgain({ job, cv })}
                  />
                ))}
              </ul>
            </Collapsible>
          )
        })}
      </div>
      {again && (
        <SingleApplyDialog
          job={again.job}
          cvs={cvs}
          hasProfile={hasProfile}
          prefs={prefs}
          assignedCv={again.cv}
          onCancel={() => setAgain(null)}
          onStart={async (batch) => {
            const failure = await onStartBatch(batch)
            if (!failure) setAgain(null)
            return failure
          }}
        />
      )}
    </section>
  )
}
