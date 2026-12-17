import { useI18n } from '../i18n'
import { isTaskActive, type Task } from '../types'

/** Progress or error of an AI task. Shows nothing once it finished successfully. */
export function TaskStatus({ task, text }: { task: Task; text: string }) {
  const { t, translateServerMessage } = useI18n()
  if (task.status === 'completed') return null
  const active = isTaskActive(task)
  return (
    <div className="max-w-prose text-sm">
      <p role="status" className={active ? 'text-accent' : 'text-danger break-words'}>
        {task.status === 'pending' ? t('taskStatus.queued') : active ? t('taskStatus.inProgress', { text }) : translateServerMessage(task.error ?? '')}
      </p>
      {task.logs.length > 0 && (
        <details>
          <summary className="text-muted hover:text-foreground mt-1">
            {t('taskStatus.log', { count: task.logs.length })}
          </summary>
          <pre
            tabIndex={0}
            className="text-muted bg-panel mt-2 max-h-48 overflow-y-auto rounded-md p-4 font-mono text-xs leading-relaxed break-words whitespace-pre-wrap"
          >
            {task.logs.map(translateServerMessage).join('\n')}
          </pre>
        </details>
      )}
    </div>
  )
}
