import { useMemo, useState } from 'react'
import { format, useI18n } from '../i18n'
import {
  OTHER_PORTALS,
  currentMatch,
  isBatchActive,
  pacingKey,
  type ApplyPacing,
  type Application,
  type Batch,
  type Cv,
  type ManualStatus,
  type Preferences,
  type Resolution,
  type ReviewDecision,
  type Task,
} from '../types'
import { AttentionCard } from './AttentionCard'
import { PacingEditor, arePacingsValid } from './PacingEditor'
import { ReviewPrompt } from './ReviewPrompt'

/** Everything the person can do to batches and applications. Each resolves to whether it worked. */
export interface ApplyActions {
  pause: (batchId: string) => Promise<boolean>
  resume: (batchId: string) => Promise<boolean>
  stop: (batchId: string) => Promise<boolean>
  review: (id: string, decision: ReviewDecision) => Promise<boolean>
  skip: (id: string) => Promise<boolean>
  resolve: (id: string, resolution: Resolution) => Promise<boolean>
  remove: (id: string) => Promise<boolean>
  setStatus: (id: string, status: ManualStatus) => Promise<boolean>
  savePacing: (pacing: ApplyPacing) => Promise<boolean>
}

interface Props {
  batch: Batch
  applications: Application[]
  cvs: Cv[]
  tasks: Task[]
  hasProfile: boolean
  prefs: Preferences
  actions: ApplyActions
  /** Only for a finished batch. */
  onDismiss?: () => void
}

/** Date given by the backend as YYYY-MM-DD, shown in the interface language. */
const localDate = (value: string) => {
  const [y, m, d] = value.split('-').map(Number)
  return format.date(new Date(y, m - 1, d), { day: 'numeric', month: 'long' })
}

/** Progress and controls of the current batch; in review mode, also the question for the next job. */
export function BatchPanel({ batch, applications, cvs, tasks, hasProfile, prefs, actions, onDismiss }: Props) {
  const { t } = useI18n()
  const active = isBatchActive(batch)
  const [confirmingStop, setConfirmingStop] = useState(false)
  const [pacing, setPacing] = useState<ApplyPacing>(prefs.apply_pacing)

  const own = useMemo(() => applications.filter((a) => a.batch_id === batch.id), [applications, batch.id])
  const byId = (id: string | null) => own.find((a) => a.id === id)
  const applying = own.find((a) => a.status === 'applying')
  const next = byId(batch.next_job_id)
  const blocked = own.find((a) => a.status === 'needs_attention')
  const keys = useMemo(() => [...new Set(own.map((a) => pacingKey(a.job, prefs)))], [own, prefs])

  const portalName = (key: string | null) =>
    !key || key === OTHER_PORTALS
      ? t('batch.pacing.other')
      : (prefs.portals.find((p) => p.domain === key)?.name ?? key)

  const status = (() => {
    if (batch.status === 'completed') return t('batch.status.completed')
    if (batch.status === 'stopped') return t('batch.status.stopped')
    if (batch.status === 'paused') {
      if (batch.pause_reason === 'daily_limit') {
        return t('batch.status.dailyLimit', {
          portal: portalName(batch.paused_portal),
          date: batch.resume_on ? localDate(batch.resume_on) : '',
        })
      }
      return t(batch.pause_reason === 'needs_attention' ? 'batch.status.pausedAttention' : 'batch.status.pausedPerson')
    }
    if (applying) return t('batch.status.applying', { title: applying.job.title })
    if (next?.status === 'awaiting_review') return t('batch.status.awaitingYou')
    if (next?.status === 'creating_cv') return t('batch.status.creatingCv', { title: next.job.title })
    if (batch.waiting_until) {
      return t('batch.status.waiting', { time: format.dateTime(batch.waiting_until, { hour: '2-digit', minute: '2-digit' }) })
    }
    return t('batch.status.running')
  })()

  const { progress } = batch
  const counts = [
    [t('batch.progress.submitted'), progress.submitted],
    [t('batch.progress.skipped'), progress.skipped],
    [t('batch.progress.needs_attention'), progress.needs_attention],
    [t('batch.progress.queued'), progress.queued + progress.applying],
  ] as const
  const done = progress.submitted + progress.skipped + progress.needs_attention
  const changedPacing = JSON.stringify(pacing) !== JSON.stringify(prefs.apply_pacing)

  return (
    <section aria-label={t('batch.panel.aria')} className="border-line bg-panel space-y-4 rounded-lg border p-4 text-sm sm:p-5">
      <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-2">
        <div className="min-w-0">
          <h2 className="font-semibold">{t(`batch.mode.${batch.mode}`)}</h2>
          <p role="status" className={batch.status === 'paused' ? 'text-danger' : 'text-accent'}>
            {status}
          </p>
          {batch.improvement && (
            <p className="text-muted">{t('batch.panel.improvement', { before: batch.improvement.before, after: batch.improvement.after })}</p>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {batch.status === 'running' && (
            <button onClick={() => actions.pause(batch.id)} className="button">
              {t('batch.panel.pause')}
            </button>
          )}
          {batch.status === 'paused' && batch.pause_reason === 'daily_limit' && (
            <button onClick={() => actions.pause(batch.id)} title={t('batch.panel.keepPausedHelp')} className="button">
              {t('batch.panel.keepPaused')}
            </button>
          )}
          {batch.status === 'paused' && (
            <button onClick={() => actions.resume(batch.id)} className="button button-accent">
              {t('batch.panel.resume')}
            </button>
          )}
          {active && !confirmingStop && (
            <button onClick={() => setConfirmingStop(true)} className="button">
              {t('batch.panel.stop')}
            </button>
          )}
          {!active && onDismiss && (
            <button onClick={onDismiss} className="button">
              {t('batch.panel.dismiss')}
            </button>
          )}
        </div>
      </div>

      {confirmingStop && active && (
        <div role="alertdialog" aria-label={t('batch.panel.stopConfirm')} className="border-danger space-y-3 rounded-md border p-3">
          <p className="leading-relaxed">{t('batch.panel.stopConfirm')}</p>
          <div className="flex gap-3">
            <button
              onClick={async () => {
                await actions.stop(batch.id)
                setConfirmingStop(false)
              }}
              className="button button-accent"
            >
              {t('batch.panel.stopYes')}
            </button>
            <button onClick={() => setConfirmingStop(false)} className="button">
              {t('batch.panel.stopNo')}
            </button>
          </div>
        </div>
      )}

      <div>
        <div
          role="progressbar"
          aria-label={t('batch.panel.aria')}
          aria-valuemin={0}
          aria-valuemax={progress.total}
          aria-valuenow={done}
          className="bg-line h-1.5 overflow-hidden rounded-full"
        >
          <div className="bg-accent h-full" style={{ width: `${progress.total ? (progress.submitted / progress.total) * 100 : 0}%` }} />
        </div>
        <dl className="mt-3 flex flex-wrap gap-x-8 gap-y-2">
          {counts.map(([name, value]) => (
            <div key={name} className="flex items-baseline gap-2">
              <dt className="text-muted">{name}</dt>
              <dd className="font-semibold tabular-nums">{value}</dd>
            </div>
          ))}
        </dl>
      </div>

      {active && batch.mode === 'review' && next && (next.status === 'awaiting_review' || next.status === 'creating_cv') && (
        <ReviewPrompt
          key={`${next.id}:${next.status}:${next.cv?.id ?? ''}`}
          application={next}
          match={currentMatch(next.job, tasks)}
          cvs={cvs}
          hasProfile={hasProfile}
          onDecide={(decision) => actions.review(next.id, decision)}
          onSkip={() => actions.skip(next.id)}
          onStop={() => setConfirmingStop(true)}
        />
      )}

      {batch.status === 'paused' && batch.pause_reason === 'needs_attention' && blocked && (
        <div className="space-y-2">
          <p className="font-medium text-pretty">
            {blocked.job.title}, {blocked.job.company}
          </p>
          <AttentionCard application={blocked} batch={batch} cvs={cvs} actions={actions} />
        </div>
      )}

      {active && (
        <details className="border-line border-t pt-3">
          <summary className="text-muted hover:text-foreground cursor-pointer">{t('batch.panel.pacing')}</summary>
          <div className="mt-3 space-y-3">
            <PacingEditor pacing={pacing} keys={keys} portals={prefs.portals} onChange={setPacing} />
            <button
              disabled={!changedPacing || !arePacingsValid(pacing, keys)}
              onClick={() => actions.savePacing(pacing)}
              className="button"
            >
              {t('batch.panel.savePacing')}
            </button>
          </div>
        </details>
      )}
    </section>
  )
}
