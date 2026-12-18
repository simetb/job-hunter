import { useState } from 'react'
import { useI18n } from '../i18n'
import { ATTENTION_REASONS, isBatchActive, type Application, type AttentionReason, type Batch, type Cv } from '../types'
import { CvSelector } from './CvSelector'
import type { ApplyActions } from './BatchPanel'

/** The agent may have pressed the submit button: retrying or applying again could send it twice. */
export const MAYBE_SENT: AttentionReason[] = ['interrupted', 'no_confirmation', 'error']

interface Props {
  application: Application
  batch: Batch | undefined
  cvs: Cv[]
  actions: ApplyActions
}

/** An application the agent could not finish: why, what is missing and what the person can do. */
export function AttentionCard({ application, batch, cvs, actions }: Props) {
  const { t, translateServerMessage } = useI18n()
  const { id, job, attention } = application
  const [chosen, setChosen] = useState<string | null>(null)
  const inActiveBatch = !!batch && isBatchActive(batch)
  // A post is applied to by the person; a job already applied to must not be sent again.
  const canRetry = inActiveBatch && job.type !== 'post' && attention?.reason !== 'already_applied'
  const cv = cvs.find((c) => c.id === chosen) ?? cvs.find((c) => c.id === application.cv?.id) ?? cvs.find((c) => c.primary)
  if (!attention) return null

  return (
    <div className="border-danger max-w-prose space-y-3 rounded-lg border p-4 text-sm">
      <p className="text-danger font-medium">{ATTENTION_REASONS[attention.reason]}</p>
      {attention.detail && <p className="leading-relaxed break-words">{translateServerMessage(attention.detail)}</p>}
      {attention.questions.length > 0 && (
        <div className="leading-relaxed">
          <p className="font-medium">{t('batch.attention.questions')}</p>
          <ul className="text-muted list-disc pl-5">
            {attention.questions.map((q) => (
              <li key={q} className="break-words">
                {translateServerMessage(q)}
              </li>
            ))}
          </ul>
        </div>
      )}
      <p className="text-muted leading-relaxed">{t('batch.attention.help')}</p>
      {job.type !== 'post' && MAYBE_SENT.includes(attention.reason) && (
        <p className="text-danger leading-relaxed">{t('batch.attention.checkBeforeRetry')}</p>
      )}
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <a href={job.url} target="_blank" rel="noopener noreferrer" className="button">
          {t('batch.attention.open')}
        </a>
        <button onClick={() => actions.resolve(id, { action: 'mark_sent' })} className="button button-accent">
          {t('batch.attention.markSent')}
        </button>
        {canRetry && (
          <>
            {cv && <CvSelector cvs={cvs} value={cv.id} onChange={setChosen} />}
            <button
              onClick={() => actions.resolve(id, cv ? { action: 'retry', cv_id: cv.id } : { action: 'retry' })}
              className="button"
            >
              {t('batch.attention.retry')}
            </button>
          </>
        )}
        {inActiveBatch ? (
          <button onClick={() => actions.skip(id)} className="text-muted hover:text-foreground underline underline-offset-4">
            {t('batch.attention.skip')}
          </button>
        ) : (
          <button onClick={() => actions.remove(id)} className="text-muted hover:text-danger underline underline-offset-4">
            {t('batch.attention.remove')}
          </button>
        )}
        {batch?.status === 'paused' && batch.pause_reason === 'needs_attention' && (
          <button onClick={() => actions.resume(batch.id)} className="button">
            {t('batch.attention.resume')}
          </button>
        )}
      </div>
    </div>
  )
}
