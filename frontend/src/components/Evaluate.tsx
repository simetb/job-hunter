import { useState, type FormEvent } from 'react'
import {
  suggestedCv,
  isTaskActive,
  type Cv,
  type NewTask,
  type Application,
  type Task,
  type EvaluationTask,
} from '../types'
import { useI18n } from '../i18n'
import { TaskStatus } from './TaskStatus'
import { JobCard } from './JobCard'

interface Props {
  evaluations: EvaluationTask[]
  currency: string
  applications: Application[]
  cvs: Cv[]
  tasks: Task[]
  hasProfile: boolean
  onPrepare: (id: string, cv: string) => void
  onMissingDocument: (reason: string) => void
  onTask: (task: NewTask) => Promise<boolean>
  onImprove: (jobs: string[], apply: boolean, requireApproval: boolean) => Promise<boolean>
  onRemove: (id: string) => void
  onViewApplications: () => void
}

/** Compares a job, given by its link, with the profile. */
export function Evaluate({
  evaluations,
  currency,
  applications,
  cvs,
  tasks,
  hasProfile,
  onPrepare,
  onMissingDocument,
  onTask,
  onImprove,
  onRemove,
  onViewApplications,
}: Props) {
  const { t } = useI18n()
  const [url, setUrl] = useState('')
  const [text, setText] = useState('')
  const [withText, setWithText] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [chosenCv, setChosenCv] = useState<Record<string, string>>({})

  const evaluate = async (e: FormEvent) => {
    e.preventDefault()
    if (!hasProfile && !cvs.length) {
      onMissingDocument(t('evaluate.needsDocument'))
      return
    }
    setSubmitting(true)
    if (await onTask({ type: 'evaluation', url, text: withText ? text : '' })) {
      setUrl('')
      setText('')
      setWithText(false)
    }
    setSubmitting(false)
  }

  return (
    <section aria-label={t('evaluate.aria')} className="space-y-6">
      <form onSubmit={evaluate} className="max-w-prose space-y-3">
        <p className="text-muted text-sm leading-relaxed">
          {t('evaluate.intro')}
        </p>
        <div>
          <label htmlFor="job-url" className="label">
            {t('evaluate.urlLabel')}
          </label>
          <div className="flex gap-2">
            <input
              id="job-url"
              required
              inputMode="url"
              maxLength={2000}
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              placeholder="https://www.linkedin.com/jobs/view/…"
              autoCapitalize="none"
              spellCheck={false}
              className="field"
            />
            <button disabled={submitting || !url.trim()} className="button button-accent">
              {t('evaluate.submit')}
            </button>
          </div>
        </div>
        <details open={withText} onToggle={(e) => setWithText(e.currentTarget.open)}>
          <summary className="text-muted hover:text-foreground text-sm">{t('evaluate.addText')}</summary>
          <textarea
            aria-label={t('evaluate.textLabel')}
            rows={6}
            maxLength={40_000}
            value={text}
            onChange={(e) => setText(e.target.value)}
            className="field mt-2 block resize-y leading-relaxed"
          />
          <p className="text-muted mt-1.5 text-sm">
            {t('evaluate.textHint')}
          </p>
        </details>
      </form>

      {evaluations.length > 0 && (
        <ul className="divide-line border-line divide-y border-t">
          {evaluations.toReversed().map((evaluation) => {
            const { id, result } = evaluation
            const key = evaluation.job_id ?? ''
            const job = result?.job
            const cv = cvs.find((c) => c.id === chosenCv[key]) ?? (job && suggestedCv(job, cvs))
            return (
              <li key={id} className="py-2">
                {!job && (
                  <a
                    href={evaluation.job.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-accent mt-4 block text-sm break-all underline-offset-4 hover:underline"
                  >
                    {evaluation.job.url}
                  </a>
                )}
                <div className="mt-2">
                  <TaskStatus task={evaluation} text={t('evaluate.status')} />
                </div>
                {result?.active === false && (
                  <p className="text-danger mt-4 text-sm">{t('evaluate.closed')}</p>
                )}
                {job && (
                  <ul>
                    <JobCard
                      job={job}
                      currency={currency}
                      application={applications.find((p) => p.id === key)}
                      cv={cv}
                      cvs={cvs}
                      tasks={tasks.filter((task) => task.job_id === key)}
                      hasProfile={hasProfile}
                      onChooseCv={(chosen) => setChosenCv((current) => ({ ...current, [key]: chosen }))}
                      onPrepare={(chosen) => onPrepare(key, chosen)}
                      onMissingDocument={onMissingDocument}
                      onTask={onTask}
                      onImprove={() => onImprove([key], false, true)}
                      onViewApplications={onViewApplications}
                    />
                  </ul>
                )}
                {!(isTaskActive(evaluation) && evaluation.status === 'running') && (
                  <div className="text-muted flex flex-wrap gap-x-4 pb-4 text-sm">
                    {evaluation.status === 'error' && (
                      <button
                        onClick={() => {
                          setUrl(evaluation.job.url)
                          setWithText(true)
                        }}
                        className="hover:text-foreground underline underline-offset-4"
                      >
                        {t('evaluate.retryWithText')}
                      </button>
                    )}
                    <button
                      onClick={() => onRemove(key)}
                      aria-label={t('evaluate.removeLabel', { name: job?.title ?? evaluation.job.url })}
                      className="hover:text-danger underline underline-offset-4"
                    >
                      {t('evaluate.remove')}
                    </button>
                  </div>
                )}
              </li>
            )
          })}
        </ul>
      )}
    </section>
  )
}
