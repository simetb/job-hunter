import { useId, useMemo, useState } from 'react'
import { useI18n } from '../i18n'
import {
  MAX_IMPROVEMENT_JOBS,
  currentMatch,
  pacingKey,
  type ApplyPacing,
  type BatchCv,
  type BatchMode,
  type Cv,
  type Job,
  type MatchChange,
  type NewBatch,
  type Preferences,
  type Task,
} from '../types'
import { ModalDialog } from './ModalDialog'
import { PacingEditor, arePacingsValid } from './PacingEditor'

interface OptionProps {
  group: string
  chosen: boolean
  disabled?: boolean
  title: string
  children?: React.ReactNode
  onChoose: () => void
}

function Option({ group, chosen, disabled, title, children, onChoose }: OptionProps) {
  return (
    <label
      className={`flex gap-3 rounded-md border p-3 ${chosen ? 'border-accent' : 'border-line'} ${
        disabled ? 'opacity-60' : 'hover:border-muted cursor-pointer'
      }`}
    >
      <input
        type="radio"
        name={group}
        checked={chosen}
        disabled={disabled}
        onChange={onChoose}
        className="mt-0.5 size-4 shrink-0"
      />
      <span className="min-w-0">
        <span className="block font-medium">{title}</span>
        {children && <span className="text-muted block leading-relaxed break-words">{children}</span>}
      </span>
    </label>
  )
}

interface Props {
  jobs: Job[]
  tasks: Task[]
  cvs: Cv[]
  hasProfile: boolean
  prefs: Preferences
  /** Average match before and after the improvement that came just before. */
  improvement?: MatchChange
  /** Step to open at: 'how' after an improvement. */
  initialStep?: 'match' | 'how'
  onCancel: () => void
  /** Starts the improvement of all the jobs together; the dialog closes if it succeeds. */
  onImprove: (jobIds: string[]) => Promise<boolean>
  /** Saves the pacing when it is given, then creates the batch. Resolves to an error message or null. */
  onStart: (batch: NewBatch, pacing: ApplyPacing | null) => Promise<string | null>
}

/** Two steps to apply to several jobs: how well they match, and how to proceed. */
export function BatchDialog({ jobs, tasks, cvs, hasProfile, prefs, improvement, initialStep, onCancel, onImprove, onStart }: Props) {
  const { t, tPlural, translateServerMessage } = useI18n()
  const group = useId()
  const uploaded = cvs.filter((c) => !c.generated)
  const defaultCv = uploaded.find((c) => c.primary) ?? uploaded[0]

  const [step, setStep] = useState<'match' | 'how'>(initialStep ?? 'match')
  const [mode, setMode] = useState<BatchMode>('uninterrupted')
  const [cvKind, setCvKind] = useState<'existing' | 'generated'>(defaultCv ? 'existing' : 'generated')
  const [cvId, setCvId] = useState(defaultCv?.id ?? '')
  const [pacing, setPacing] = useState<ApplyPacing>(prefs.apply_pacing)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const keys = useMemo(() => [...new Set(jobs.map((j) => pacingKey(j, prefs)))], [jobs, prefs])
  const average = Math.round(jobs.reduce((sum, j) => sum + currentMatch(j, tasks), 0) / Math.max(jobs.length, 1))
  const posts = jobs.filter((j) => j.type === 'post').length
  const canImprove = hasProfile && jobs.length <= MAX_IMPROVEMENT_JOBS
  const changed = JSON.stringify(pacing) !== JSON.stringify(prefs.apply_pacing)
  const valid = arePacingsValid(pacing, keys)
  const needsCv = mode === 'uninterrupted' && cvKind === 'existing' && !cvId

  const submit = async () => {
    setBusy(true)
    setError(null)
    const cv: BatchCv | undefined =
      mode === 'uninterrupted' ? (cvKind === 'generated' ? { kind: 'generated' } : { kind: 'existing', cv_id: cvId }) : undefined
    const batch: NewBatch = { job_ids: jobs.map((j) => j.key), mode, ...(cv && { cv }), improvement: improvement ?? null }
    const failure = await onStart(batch, changed ? pacing : null)
    if (failure) {
      setError(failure)
      setBusy(false)
    }
  }

  return (
    <ModalDialog labelledBy="heading-batch" onClose={onCancel} width="max-w-2xl">
      <div className="space-y-5">
        <div className="space-y-1">
          <h2 id="heading-batch" className="text-base font-semibold">
            {tPlural('batch.dialog.title', jobs.length)}
          </h2>
          <p className="text-muted">{t(step === 'match' ? 'batch.dialog.step1' : 'batch.dialog.step2')}</p>
        </div>

        {step === 'match' ? (
          <>
            <div className="space-y-2">
              <p className="text-muted">{t('batch.match.average')}</p>
              <p className="text-accent text-3xl font-semibold tabular-nums">
                {improvement ? (
                  <>
                    <span className="text-muted">{improvement.before}% → </span>
                    {improvement.after}%
                  </>
                ) : (
                  `${average}%`
                )}
              </p>
              <p className="text-muted max-w-prose leading-relaxed">
                {improvement ? t('batch.match.improved') : t('batch.match.help')}
              </p>
            </div>
            {!improvement && (
              <div className="space-y-2">
                <button
                  type="button"
                  disabled={!canImprove || busy}
                  onClick={async () => {
                    setBusy(true)
                    const started = await onImprove(jobs.map((j) => j.key))
                    if (!started) setBusy(false)
                  }}
                  className="button"
                >
                  {t('batch.match.improve')}
                </button>
                {!hasProfile && <p className="text-muted">{t('batch.match.needsProfile')}</p>}
                {hasProfile && jobs.length > MAX_IMPROVEMENT_JOBS && (
                  <p className="text-muted">{t('batch.match.tooMany', { max: MAX_IMPROVEMENT_JOBS })}</p>
                )}
              </div>
            )}
            <div className="flex justify-end gap-3">
              <button type="button" onClick={onCancel} className="button">
                {t('batch.cancel')}
              </button>
              <button type="button" onClick={() => setStep('how')} className="button button-accent">
                {improvement ? t('batch.next') : t('batch.match.skip')}
              </button>
            </div>
          </>
        ) : (
          <form
            onSubmit={(e) => {
              e.preventDefault()
              void submit()
            }}
            className="space-y-5"
          >
            <fieldset className="space-y-2">
              <legend className="label">{t('batch.how.legend')}</legend>
              <Option group={`${group}-mode`} chosen={mode === 'uninterrupted'} title={t('batch.how.uninterrupted')} onChoose={() => setMode('uninterrupted')}>
                {t('batch.how.uninterruptedHelp')}
              </Option>
              {mode === 'uninterrupted' && (
                <div className="border-line ml-7 space-y-2 border-l pl-4">
                  <Option
                    group={`${group}-cv`}
                    chosen={cvKind === 'existing'}
                    disabled={!defaultCv}
                    title={t('batch.how.sameCv')}
                    onChoose={() => setCvKind('existing')}
                  >
                    {defaultCv ? (
                      <select
                        aria-label={t('batch.how.cvLabel')}
                        value={cvId}
                        onChange={(e) => {
                          setCvId(e.target.value)
                          setCvKind('existing')
                        }}
                        className="field mt-1 !py-1.5"
                      >
                        {uploaded.map((cv) => (
                          <option key={cv.id} value={cv.id}>
                            {cv.name}
                          </option>
                        ))}
                      </select>
                    ) : (
                      t('batch.how.noCv')
                    )}
                  </Option>
                  <Option
                    group={`${group}-cv`}
                    chosen={cvKind === 'generated'}
                    disabled={!hasProfile}
                    title={t('batch.how.generated')}
                    onChoose={() => setCvKind('generated')}
                  >
                    {hasProfile ? t('batch.how.generatedHelp') : t('batch.cvChoice.needsProfile')}
                  </Option>
                </div>
              )}
              <Option group={`${group}-mode`} chosen={mode === 'review'} title={t('batch.how.review')} onChoose={() => setMode('review')}>
                {t('batch.how.reviewHelp')}
              </Option>
            </fieldset>

            <p className="text-muted leading-relaxed">{t('batch.how.note')}</p>
            {posts > 0 && <p className="text-muted leading-relaxed">{tPlural('batch.how.posts', posts)}</p>}

            <section aria-labelledby={`${group}-pacing`} className="space-y-3">
              <h3 id={`${group}-pacing`} className="label">
                {t('batch.pacing.title')}
              </h3>
              <PacingEditor pacing={pacing} keys={keys} portals={prefs.portals} onChange={setPacing} disabled={busy} />
            </section>

            {error && (
              <p role="alert" className="text-danger">
                {translateServerMessage(error)}
              </p>
            )}
            <div className="flex justify-between gap-3">
              <button type="button" disabled={busy} onClick={() => setStep('match')} className="button">
                {t('batch.back')}
              </button>
              <div className="flex gap-3">
                <button type="button" onClick={onCancel} className="button">
                  {t('batch.cancel')}
                </button>
                <button disabled={busy || !valid || needsCv} className="button button-accent">
                  {t('batch.how.start')}
                </button>
              </div>
            </div>
          </form>
        )}
      </div>
    </ModalDialog>
  )
}
