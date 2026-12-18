import { useState } from 'react'
import { useI18n } from '../i18n'
import { OTHER_PORTALS, pacingFor, pacingKey, type Cv, type Job, type NewBatch, type Preferences } from '../types'
import { CvChoice, initialPick, pickToDecision, type CvPick } from './CvChoice'
import { ModalDialog } from './ModalDialog'
import { WarningIcon } from './PacingEditor'

interface Props {
  job: Job
  cvs: Cv[]
  hasProfile: boolean
  prefs: Preferences
  /** CV already assigned to the application, if any. */
  assignedCv?: string | null
  onCancel: () => void
  /** Creates the batch. Resolves to an error message, or null when it was created. */
  onStart: (batch: NewBatch) => Promise<string | null>
}

/** Asks which CV to apply to one job with. The job becomes a batch of one in review mode. */
export function SingleApplyDialog({ job, cvs, hasProfile, prefs, assignedCv, onCancel, onStart }: Props) {
  const { t, translateServerMessage } = useI18n()
  const [pick, setPick] = useState<CvPick | null>(() => initialPick(job, cvs, assignedCv))
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const isPost = job.type === 'post'
  const key = pacingKey(job, prefs)
  const pacing = pacingFor(key, prefs.apply_pacing)

  return (
    <ModalDialog labelledBy="heading-single-apply" onClose={onCancel}>
      <form
        onSubmit={async (e) => {
          e.preventDefault()
          if (!pick) return
          setSubmitting(true)
          setError(null)
          const failure = await onStart({ job_ids: [job.key], mode: 'review', first: pickToDecision(pick) })
          if (failure) {
            setError(failure)
            setSubmitting(false)
          }
        }}
        className="space-y-5"
      >
        <div className="space-y-1">
          <h2 id="heading-single-apply" className="text-base font-semibold">
            {t('batch.single.title')}
          </h2>
          <p className="text-muted break-words">
            {job.title}, {job.company}
          </p>
        </div>

        <CvChoice job={job} cvs={cvs} hasProfile={hasProfile} value={pick} onChange={setPick} />

        <p className="text-muted leading-relaxed">{t(isPost ? 'batch.single.notePost' : 'batch.single.note')}</p>

        {!isPost && (
          <p className="flex gap-2 leading-relaxed">
            <WarningIcon className="text-danger mt-0.5" />
            <span>
              {t('batch.single.pacing', {
                portal: key === OTHER_PORTALS ? t('batch.pacing.other') : job.portal,
                min: pacing.min_minutes,
                max: pacing.max_minutes,
              })}{' '}
              {pacing.daily_cap !== null && t('batch.single.cap', { cap: pacing.daily_cap })} {t('batch.pacing.warning')}
            </span>
          </p>
        )}

        {error && (
          <p role="alert" className="text-danger">
            {translateServerMessage(error)}
          </p>
        )}
        <div className="flex justify-end gap-3">
          <button type="button" onClick={onCancel} className="button">
            {t('batch.cancel')}
          </button>
          <button disabled={submitting || !pick} className="button button-accent">
            {t('batch.single.apply')}
          </button>
        </div>
      </form>
    </ModalDialog>
  )
}
