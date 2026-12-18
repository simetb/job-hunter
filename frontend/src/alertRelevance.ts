import type { AppAlert, Application, Batch } from './types'

/**
 * Whether what an alert asks for has already been dealt with, so it can stop showing: the decision was taken, the
 * application no longer needs attention, or the batch is no longer held by the daily limit. Other kinds stay until
 * the person dismisses them.
 */
export function isAlertSettled(
  alert: Pick<AppAlert, 'kind' | 'values'>,
  applications: Pick<Application, 'id' | 'status'>[],
  batches: Pick<Batch, 'id' | 'status' | 'pause_reason'>[],
): boolean {
  const { kind, values } = alert
  const application = () => applications.find((a) => a.id === values.job_id)
  if (kind === 'batch_awaiting_review') return application()?.status !== 'awaiting_review'
  if (kind === 'batch_needs_attention') return application()?.status !== 'needs_attention'
  if (kind === 'batch_daily_limit') {
    const batch = batches.find((b) => b.id === values.batch_id)
    return !(batch?.status === 'paused' && batch.pause_reason === 'daily_limit')
  }
  return false
}
