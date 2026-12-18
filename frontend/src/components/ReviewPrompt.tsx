import { useState } from 'react'
import { useI18n } from '../i18n'
import type { Application, Cv, ReviewDecision } from '../types'
import { CvChoice, initialPick, pickToDecision, type CvPick } from './CvChoice'

interface Props {
  application: Application
  match: number
  cvs: Cv[]
  hasProfile: boolean
  onDecide: (decision: ReviewDecision) => void
  onSkip: () => void
  onStop: () => void
}

/** Review mode: asks which CV to use for the next job before the agent applies. */
export function ReviewPrompt({ application, match, cvs, hasProfile, onDecide, onSkip, onStop }: Props) {
  const { t } = useI18n()
  const { job } = application
  const [pick, setPick] = useState<CvPick | null>(() => initialPick(job, cvs, application.cv?.id))

  if (application.status === 'creating_cv') {
    return (
      <div role="status" className="border-accent space-y-1 rounded-lg border p-4 text-sm">
        <p className="font-medium">{t('batch.review.title', { title: job.title, company: job.company })}</p>
        <p className="text-accent">{t('batch.review.creatingCv')}</p>
        <button onClick={onSkip} className="text-muted hover:text-foreground underline underline-offset-4">
          {t('batch.review.skip')}
        </button>
      </div>
    )
  }

  return (
    <div className="border-accent space-y-4 rounded-lg border p-4 text-sm">
      <div>
        <p className="text-accent font-medium">{t('batch.review.heading')}</p>
        <h3 className="font-semibold text-pretty">{job.title}</h3>
        <p className="text-muted">
          {t('batch.review.meta', { company: job.company, portal: job.portal, match })}
        </p>
      </div>
      <CvChoice job={job} cvs={cvs} hasProfile={hasProfile} value={pick} onChange={setPick} />
      <div className="flex flex-wrap items-center gap-3">
        <button
          disabled={!pick}
          onClick={() => pick && onDecide(pickToDecision(pick))}
          className="button button-accent"
        >
          {pick?.kind === 'create' ? t('batch.review.createCv') : t('batch.review.continue')}
        </button>
        <button onClick={onSkip} className="button">
          {t('batch.review.skip')}
        </button>
        <button onClick={onStop} className="text-muted hover:text-danger px-2 underline underline-offset-4">
          {t('batch.review.stop')}
        </button>
      </div>
    </div>
  )
}
