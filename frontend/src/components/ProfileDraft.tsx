import { useI18n } from '../i18n'
import { isTaskActive, type ProfileTask } from '../types'
import { TaskStatus } from './TaskStatus'

interface Props {
  task: ProfileTask
  hasProfile: boolean
  onRetry: () => void
  onSave: () => void
  onDiscard: () => void
}

/** Profile the AI wrote from a CV, to review before saving it. */
export function ProfileDraft({ task, hasProfile, onRetry, onSave, onDiscard }: Props) {
  const { t, translateServerMessage } = useI18n()
  const active = isTaskActive(task)
  const draft = active ? null : task.result
  return (
    <div className="space-y-4 text-sm">
      <TaskStatus task={task} text={t('profileDraft.reading')} />
      {draft && (
        <>
          <p className="font-medium">{t('profileDraft.title')}</p>
          <pre
            tabIndex={0}
            className="bg-panel max-h-96 overflow-y-auto rounded-md p-4 font-mono text-xs leading-relaxed break-words whitespace-pre-wrap"
          >
            {draft.profile}
          </pre>
          {draft.warnings.length > 0 && (
            <div className="max-w-prose leading-relaxed">
              <p className="font-medium">{t('profileDraft.review')}</p>
              <ul className="text-muted list-disc pl-5">
                {draft.warnings.map((a) => (
                  <li key={a}>{translateServerMessage(a)}</li>
                ))}
              </ul>
            </div>
          )}
          <p className="text-muted max-w-prose leading-relaxed">
            {t('profileDraft.after')}
            {hasProfile && ` ${t('profileDraft.merged')}`}
          </p>
        </>
      )}
      {!active && (
        <div className="flex flex-wrap items-center gap-3">
          {draft && (
            <button onClick={onSave} className="button button-accent">
              {t('profileDraft.save')}
            </button>
          )}
          {task.status === 'error' && (
            <button onClick={onRetry} className="button">
              {t('profileDraft.retry')}
            </button>
          )}
          <button onClick={onDiscard} className="text-muted hover:text-danger underline underline-offset-4">
            {t('profileDraft.discard')}
          </button>
        </div>
      )}
    </div>
  )
}
