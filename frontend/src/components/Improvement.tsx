import { useState } from 'react'
import { useI18n } from '../i18n'
import { isTaskActive, type ImprovedJob, type Answer, type Task, type ImprovementTask } from '../types'
import { InterviewForm } from './Interview'
import { TaskStatus } from './TaskStatus'
import { Collapsible } from './Collapsible'

const TARGET = 'improvement:target'

interface RowProps {
  name: string
  rated: ImprovedJob | undefined
  target: number
  /** Without `onChoose`, it cannot be chosen. */
  chosen: boolean
  onChoose?: (checked: boolean) => void
}

function Row({ name, rated, target, chosen, onChoose }: RowProps) {
  const { t, tPlural, translateServerMessage } = useI18n()
  const reached = !!rated && rated.match >= target
  return (
    <li className="space-y-2 py-4">
      <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
        {onChoose ? (
          <label className="flex min-w-0 cursor-pointer items-baseline gap-3 font-medium">
            <input
              type="checkbox"
              checked={chosen}
              onChange={(e) => onChoose(e.target.checked)}
              className="size-4 shrink-0 translate-y-0.5"
            />
            <span className="min-w-0 break-words">{name}</span>
          </label>
        ) : (
          <p className="min-w-0 font-medium break-words">{name}</p>
        )}
        {rated && (
          <p className="shrink-0 tabular-nums">
            <span className="text-muted">{rated.initial_match}% → </span>
            <span className="text-accent font-semibold">{rated.match}%</span>
            <span className="text-muted ml-3">
              {reached ? t('improvement.reached') : tPlural('improvement.pointsAway', target - rated.match)}
            </span>
          </p>
        )}
      </div>
      {rated?.reason && <p className="text-muted leading-relaxed">{translateServerMessage(rated.reason)}</p>}
      {rated && rated.gaps.length > 0 && (
        <Collapsible id="improvement.gaps" level="h4" title={t('improvement.gaps', { count: rated.gaps.length })} defaultOpen={false}>
          <ul className="space-y-2">
            {rated.gaps.map((p) => (
              <li key={p.requirement}>
                {p.requirement}
                <span className="text-muted block leading-relaxed">{p.reason}</span>
              </li>
            ))}
          </ul>
        </Collapsible>
      )}
    </li>
  )
}

interface Props {
  task: ImprovementTask
  tasks: Task[]
  onAnswer: (answers: Answer[]) => Promise<boolean>
  /** Saves the profile and creates a CV for each of the given jobs. */
  onFinish: (jobs: string[]) => Promise<boolean>
  onDiscard: () => void
}

/** Completes the profile with questions about what one or several jobs ask for. */
export function Improvement({ task, tasks, onAnswer, onFinish, onDiscard }: Props) {
  const { t, tPlural } = useI18n()
  const [target, setTarget] = useState(() => Number(localStorage.getItem(TARGET)) || 85)
  const [excluded, setExcluded] = useState<ReadonlySet<string>>(new Set())
  const [saving, setSaving] = useState(false)

  const active = isTaskActive(task)
  const { result, jobs } = task
  const questions = result?.questions ?? []
  const several = jobs.length > 1
  const chosen = jobs.map((o) => o.job_id).filter((id) => !excluded.has(id))
  const rated = result?.jobs ?? []
  const average = (pick: (o: ImprovedJob) => number) =>
    Math.round(rated.reduce((sum, o) => sum + pick(o), 0) / Math.max(rated.length, 1))
  const toAnalyze = tasks.filter(
    (other) => other.type === 'analysis' && isTaskActive(other) && jobs.some((o) => o.job_id === other.job_id),
  ).length

  const finish = async (ids: string[]) => {
    setSaving(true)
    if (!(await onFinish(ids))) setSaving(false)
  }

  return (
    <section aria-labelledby="heading-improvement" className="space-y-8 text-sm">
      <div className="max-w-prose space-y-2">
        <h2 id="heading-improvement" className="text-base font-semibold">
          {t('improvement.heading')}
        </h2>
        <p className="text-muted leading-relaxed">
          {t(several ? 'improvement.intro.multiple' : 'improvement.intro.single')}
        </p>
      </div>

      {task.apply && result && rated.length > 0 && (
        <p className="tabular-nums">
          <span className="text-muted">{t('improvement.average')} </span>
          <span className="text-muted">{average((o) => o.initial_match)}% → </span>
          <span className="text-accent text-lg font-semibold">{average((o) => o.match)}%</span>
        </p>
      )}

      <div>
        <label className="flex flex-wrap items-center gap-3">
          {t('improvement.target')}
          <input
            type="range"
            min={50}
            max={100}
            step={5}
            value={target}
            onChange={(e) => {
              setTarget(e.target.valueAsNumber)
              localStorage.setItem(TARGET, e.target.value)
            }}
            className="w-40"
          />
          <span className="w-10 tabular-nums">{target}%</span>
        </label>
        <Collapsible id="improvement.jobs" level="h3" title={t('improvement.jobs')} count={jobs.length} className="mt-3">
        <ul className="divide-line border-line divide-y border-y">
          {jobs.map(({ job_id: id, job }) => (
            <Row
              key={id}
              name={`${job.title}, ${job.company}`}
              rated={result?.jobs.find((o) => o.job_id === id)}
              target={target}
              chosen={!excluded.has(id)}
              onChoose={
                several && result && !active && !task.apply
                  ? (checked) =>
                      setExcluded((current) => {
                        const added = new Set(current)
                        if (checked) added.delete(id)
                        else added.add(id)
                        return added
                      })
                  : undefined
              }
            />
          ))}
        </ul>
        </Collapsible>
      </div>

      {toAnalyze > 0 && task.status === 'pending' ? (
        <p role="status" className="text-accent">
          {tPlural('improvement.analyzing', toAnalyze)}
        </p>
      ) : (
        <TaskStatus task={task} text={t('improvement.comparing')} />
      )}
      {task.status === 'error' && (
        <button onClick={() => onAnswer([])} className="button">
          {t('improvement.retry')}
        </button>
      )}

      {task.status === 'completed' && questions.length > 0 && (
        <InterviewForm key={task.created} round={task.created} questions={questions} onSubmit={onAnswer} />
      )}

      {result && !active && (
        <div className="border-line space-y-4 border-t pt-6">
          {result.changes.length > 0 ? (
            <Collapsible id="improvement.changes" level="h3" title={t('improvement.changes')} count={result.changes.length}>
              <ul className="max-w-prose list-disc space-y-1 pl-5 leading-relaxed">
                {result.changes.map((c) => (
                  <li key={c}>{c}</li>
                ))}
              </ul>
            </Collapsible>
          ) : (
            <>
              <h3 className="font-medium">{t('improvement.changes')}</h3>
              <p className="text-muted">{t('improvement.noChanges')}</p>
            </>
          )}
          <Collapsible id="improvement.viewProfile" level="h4" title={t('improvement.viewProfile')} defaultOpen={false}>
            <pre
              tabIndex={0}
              className="bg-panel max-h-96 overflow-y-auto rounded-md p-4 font-mono text-xs leading-relaxed break-words whitespace-pre-wrap"
            >
              {result.profile}
            </pre>
          </Collapsible>
          <p className="text-muted max-w-prose leading-relaxed">
            {[
              t(questions.length > 0 ? 'improvement.finishNow' : 'improvement.noMoreQuestions'),
              task.apply && t('improvement.continueToApply'),
              t('improvement.backup'),
            ]
              .filter(Boolean)
              .join(' ')}
          </p>
          <div className="flex flex-wrap items-center gap-3">
            {task.apply ? (
              <button disabled={saving} onClick={() => finish([])} className="button button-accent">
                {t('improvement.saveContinue')}
              </button>
            ) : (
              <>
                <button
                  disabled={saving || !chosen.length}
                  onClick={() => finish(chosen)}
                  className="button button-accent"
                >
                  {tPlural('improvement.saveCreate', chosen.length)}
                </button>
                <button disabled={saving} onClick={() => finish([])} className="button">
                  {t('improvement.saveOnly')}
                </button>
              </>
            )}
          </div>
        </div>
      )}

      {task.status !== 'running' && (
        <button onClick={onDiscard} className="text-muted hover:text-danger underline underline-offset-4">
          {active ? t('improvement.cancel') : t('improvement.discard')}
        </button>
      )}
    </section>
  )
}
