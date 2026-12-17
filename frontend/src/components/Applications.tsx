import { useState } from 'react'
import { cvUrl } from '../api'
import { isInPreparation, type Cv, type ManualStatus, type JobCvPair, type Application } from '../types'
import { ChooseChromeNotice } from './ChooseChromeNotice'
import { HowToApply } from './HowToApply'
import { CvSelector } from './CvSelector'
import { formatSalary } from './JobCard'
import { format, useI18n } from '../i18n'

interface Props {
  applications: Application[]
  cvs: Cv[]
  currency: string
  onPrepare: (id: string, cv: string) => void
  onSetStatus: (id: string, status: ManualStatus) => void
  onApprove: (approved: JobCvPair[]) => void
  onRemoveFromQueue: (id: string) => void
}

const STAGES = ['ready', 'submitted', 'interview', 'offer'] as const
const MANUAL: ManualStatus[] = ['submitted', 'interview', 'offer', 'rejected']

const shortDate = (date: string) =>
  format.date(date, { day: 'numeric', month: 'short' })

/** Furthest stage; a rejected application keeps the one it reached. */
function stageReached({ status, history }: Application) {
  if (status !== 'rejected') return STAGES.indexOf(status as (typeof STAGES)[number])
  const previous = history.findLast((h) => h.status !== 'rejected')?.status
  return Math.max(1, STAGES.indexOf(previous as (typeof STAGES)[number]))
}

function Stages({ application }: { application: Application }) {
  const { t } = useI18n()
  const reached = stageReached(application)
  return (
    <ol aria-label={t('applications.progress')} className="grid grid-cols-4 gap-2">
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

function Row({ application, cvs, currency, onPrepare, onSetStatus, onApprove, onRemoveFromQueue }: { application: Application } & Omit<Props, 'applications'>) {
  const { t, translateServerMessage } = useI18n()
  const { id, job, status, error, summary, todo, logs } = application
  const [chosen, setChosen] = useState<string | null>(null)
  const cv =
    cvs.find((c) => c.id === chosen) ?? cvs.find((c) => c.id === application.cv?.id) ?? cvs.find((c) => c.primary)
  const manual = MANUAL.includes(status as ManualStatus)
  const busy = isInPreparation(application)
  const awaitingApproval = status === 'awaiting_approval'
  const isPost = job.type === 'post'
  const failure = status === 'error' || status === 'rejected'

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

      <Stages application={application} />

      {error && <p className="text-danger max-w-prose text-sm break-words">{translateServerMessage(error)}</p>}
      {status === 'preparing' && <ChooseChromeNotice logs={logs} />}
      {!manual && summary && <p className="max-w-prose text-sm leading-relaxed">{translateServerMessage(summary)}</p>}
      {!manual && isPost && <HowToApply text={job.how_to_apply} />}
      {!manual && !isPost && todo.length > 0 && (
        <div className="max-w-prose text-sm leading-relaxed">
          <p className="font-medium">{t('applications.pendingData')}</p>
          <ul className="text-muted list-disc pl-5">
            {todo.map((p) => (
              <li key={p}>{translateServerMessage(p)}</li>
            ))}
          </ul>
        </div>
      )}
      {awaitingApproval && cv && (
        <div className="border-accent max-w-prose space-y-3 rounded-lg border p-4 text-sm">
          <p className="font-medium">{t('applications.awaitingCv')}</p>
          {cv.warnings.length > 0 && (
            <ul className="text-muted list-disc space-y-1 pl-5 leading-relaxed">
              {cv.warnings.map((a) => (
                <li key={a}>{translateServerMessage(a)}</li>
              ))}
            </ul>
          )}
          <CvSelector cvs={cvs} value={cv.id} onChange={setChosen} />
          <div className="flex flex-wrap items-center gap-2">
            <a href={cvUrl(cv.id)} target="_blank" rel="noopener" className="button">
              {t('applications.viewCv')}
            </a>
            <button onClick={() => onApprove([{ job_id: id, cv_id: cv.id }])} className="button button-accent">
              {t('applications.approve')}
            </button>
            <button
              onClick={() => onRemoveFromQueue(id)}
              className="text-muted hover:text-danger px-2 underline underline-offset-4"
            >
              {t('applications.discard')}
            </button>
          </div>
        </div>
      )}
      {status === 'ready' && (
        <p className="text-muted text-sm">
          {t(isPost ? 'applications.readyPost' : 'applications.readyJob')}
        </p>
      )}

      <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-sm">
        {!busy && !awaitingApproval && (
          <label className="flex items-center gap-2">
            {t('applications.progress')}
            <select
              value={manual ? status : ''}
              onChange={(e) => onSetStatus(id, e.target.value as ManualStatus)}
              className="field !w-auto !py-1.5"
            >
              {!manual && <option value="">{t('applications.notSubmitted')}</option>}
              {MANUAL.map((m) => (
                <option key={m} value={m}>
                  {t(`applicationStatus.${m}`)}
                </option>
              ))}
            </select>
          </label>
        )}
        {(status === 'pending' || status === 'creating_cv') && (
          <button
            onClick={() => onRemoveFromQueue(id)}
            aria-label={t('applications.removeFromQueueLabel', { title: job.title })}
            className="text-muted hover:text-foreground underline underline-offset-4"
          >
            {t('applications.removeFromQueue')}
          </button>
        )}
        {!busy && !awaitingApproval && !manual && cv && (
          <>
            {isPost && (
              <a href={cvUrl(cv.id)} target="_blank" rel="noopener" className="button">
                {t('applications.viewCv')}
              </a>
            )}
            <CvSelector cvs={cvs} value={cv.id} onChange={setChosen} />
            <button
              onClick={() => onPrepare(id, cv.id)}
              className="text-muted hover:text-foreground underline underline-offset-4"
            >
              {t(isPost ? 'applications.changeCv' : 'applications.prepareAgain')}
            </button>
          </>
        )}
        <a
          href={job.url}
          target="_blank"
          rel="noopener noreferrer"
          className="text-accent underline-offset-4 hover:underline"
        >
          {t(isPost ? 'applications.viewPost' : 'applications.viewJob', { portal: job.portal })}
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

export function Applications({ applications, ...rest }: Props) {
  const { t } = useI18n()
  if (!applications.length) {
    return (
      <p className="text-muted max-w-prose text-sm leading-relaxed">
        {t('applications.empty')}
      </p>
    )
  }

  const count = (...statuses: string[]) => applications.filter((p) => statuses.includes(p.status)).length
  const summary = [
    [t('applications.notSubmitted'), count('creating_cv', 'awaiting_approval', 'pending', 'preparing', 'needs_action', 'ready', 'error')],
    [t('applications.count.submitted'), count('submitted')],
    [t('applications.count.interview'), count('interview')],
    [t('applications.count.offer'), count('offer')],
    [t('applications.count.rejected'), count('rejected')],
  ] as const

  const awaitingApproval = applications.filter((p) => p.status === 'awaiting_approval')

  return (
    <section aria-label={t('applications.section')}>
      <dl className="border-line flex flex-wrap gap-x-8 gap-y-3 border-b pb-5 text-sm">
        {summary.map(([name, total]) => (
          <div key={name} className="flex items-baseline gap-2">
            <dt className="text-muted">{name}</dt>
            <dd className="font-semibold tabular-nums">{total}</dd>
          </div>
        ))}
      </dl>
      {awaitingApproval.length > 1 && (
        <div className="border-line flex flex-wrap items-center justify-between gap-x-6 gap-y-3 border-b py-4 text-sm">
          <p>{t('applications.awaitingMany', { count: awaitingApproval.length })}</p>
          <button
            onClick={() => rest.onApprove(awaitingApproval.map((p) => ({ job_id: p.id })))}
            className="button button-accent"
          >
            {t('applications.approveAll', { count: awaitingApproval.length })}
          </button>
        </div>
      )}
      <ul className="divide-line divide-y">
        {applications.map((p) => (
          <Row key={p.id} application={p} {...rest} />
        ))}
      </ul>
    </section>
  )
}
