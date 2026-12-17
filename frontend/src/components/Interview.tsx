import { useState } from 'react'
import { useI18n, t as translate } from '../i18n'
import { isTaskActive, type Question, type Answer, type InterviewTask } from '../types'
import { TaskStatus } from './TaskStatus'

/** First round when there is no CV or profile to start from. */
const initialQuestions = (): Question[] => [
  { question: translate('interview.q1'), hint: translate('interview.h1') },
  { question: translate('interview.q2'), hint: translate('interview.h2') },
  { question: translate('interview.q3'), hint: translate('interview.h3') },
  { question: translate('interview.q4'), hint: translate('interview.h4') },
  { question: translate('interview.q5'), hint: translate('interview.h5') },
  { question: translate('interview.q6'), hint: translate('interview.h6') },
]

interface InterviewFormProps {
  /** Identifies the round, to restore what was typed if the tab changes or the page reloads. */
  round: string
  questions: Question[]
  onSubmit: (answers: Answer[]) => Promise<boolean>
}

export function InterviewForm({ round, questions, onSubmit }: InterviewFormProps) {
  const { t } = useI18n()
  const key = `interview:${round}`
  const [texts, setTexts] = useState<Record<string, string>>(() => JSON.parse(sessionStorage.getItem(key) ?? '{}'))
  const [submitting, setSubmitting] = useState(false)
  const answered = questions.filter((p) => texts[p.question]?.trim()).length
  const initial = round === 'initial'

  const write = (question: string, text: string) => {
    const added = { ...texts, [question]: text }
    setTexts(added)
    sessionStorage.setItem(key, JSON.stringify(added))
  }

  return (
    <form
      onSubmit={async (e) => {
        e.preventDefault()
        setSubmitting(true)
        const submitted = await onSubmit(
          questions.map(({ question }) => ({ question, answer: texts[question]?.trim() ?? '' })),
        )
        if (submitted) sessionStorage.removeItem(key)
        else setSubmitting(false)
      }}
      className="max-w-prose space-y-6"
    >
      {questions.map(({ question, hint }, i) => (
        <div key={question}>
          <label htmlFor={`question-${i}`} className="label">
            {question}
          </label>
          <p id={`hint-${i}`} className="text-muted mb-2 text-sm">
            {hint}
          </p>
          <textarea
            id={`question-${i}`}
            aria-describedby={`hint-${i}`}
            rows={3}
            maxLength={5000}
            value={texts[question] ?? ''}
            onChange={(e) => write(question, e.target.value)}
            className="field leading-relaxed"
          />
        </div>
      ))}
      <div className="flex flex-wrap items-center gap-3 text-sm">
        <button disabled={submitting || (initial && answered === 0)} className="button button-accent">
          {answered || initial ? t('interview.submit') : t('interview.skip')}
        </button>
        <span className="text-muted">
          {t('interview.progress', { answered, total: questions.length })}
        </span>
      </div>
    </form>
  )
}

interface Props {
  task: InterviewTask | undefined
  hasProfile: boolean
  onAnswer: (answers: Answer[]) => Promise<boolean>
  onSave: () => void
  onDiscard: () => void
}

export function Interview({ task, hasProfile, onAnswer, onSave, onDiscard }: Props) {
  const { t } = useI18n()
  const active = isTaskActive(task)
  const questions = task?.result?.questions ?? []
  const draft = task?.result?.profile

  return (
    <div className="space-y-6">
      {!task && <InterviewForm round="initial" questions={initialQuestions()} onSubmit={onAnswer} />}

      {task && <TaskStatus task={task} text={t('interview.reading')} />}
      {task?.status === 'error' && (
        <div className="flex flex-wrap items-center gap-3 text-sm">
          <button onClick={() => onAnswer([])} className="button">
            {t('interview.retry')}
          </button>
          <span className="text-muted">{t('interview.answersSaved')}</span>
        </div>
      )}
      {task?.status === 'completed' &&
        (questions.length > 0 ? (
          <InterviewForm key={task.created} round={task.created} questions={questions} onSubmit={onAnswer} />
        ) : (
          <p className="text-sm">{t('interview.noMore')}</p>
        ))}

      {draft && !active && (
        <div className="border-line space-y-3 border-t pt-5 text-sm">
          <details open={questions.length === 0}>
            <summary className="font-medium">{t('interview.draft')}</summary>
            <pre
              tabIndex={0}
              className="bg-panel mt-3 max-h-96 overflow-y-auto rounded-md p-4 font-mono text-xs leading-relaxed break-words whitespace-pre-wrap"
            >
              {draft}
            </pre>
          </details>
          <p className="text-muted max-w-prose leading-relaxed">
            {t('interview.draftNote')}
            {hasProfile && ` ${t('interview.replaces')}`}
          </p>
          <button onClick={onSave} className="button button-accent">
            {t('interview.save')}
          </button>
        </div>
      )}

      {!active && (
        <button onClick={onDiscard} className="text-muted hover:text-danger text-sm underline underline-offset-4">
          {task ? t('interview.discard') : t('interview.cancel')}
        </button>
      )}
    </div>
  )
}
