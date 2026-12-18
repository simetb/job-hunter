import type { Diagnostics, ExternalAi, Provider, Task } from './types'

const AGENTS = ['claude', 'codex'] as const

/** Latest diagnostics result, ignoring checks still running or failed (they have no result). */
export function latestDiagnostics(tasks: Pick<Task, 'type' | 'created' | 'result'>[]): Diagnostics | null {
  let latest: { created: string; result: Diagnostics } | null = null
  for (const task of tasks) {
    if (task.type !== 'diagnostics' || !task.result) continue
    if (!latest || task.created > latest.created) latest = { created: task.created, result: task.result as Diagnostics }
  }
  return latest?.result ?? null
}

/**
 * AIs ready to use: an agent with a version, a session and no problem; the external AI once a connection is saved.
 * Returns null while it cannot be known yet (no diagnostics result, or external AI not loaded).
 */
export function configuredProviders(
  tasks: Pick<Task, 'type' | 'created' | 'result'>[],
  externalAi: ExternalAi | null | undefined,
): Provider[] | null {
  const diagnostics = latestDiagnostics(tasks)
  if (!diagnostics || externalAi === undefined) return null
  const ready: Provider[] = AGENTS.filter((agent) => {
    const state = diagnostics.agents[agent]
    return !!state && !!state.version && state.logged_in && !state.problem
  })
  if (externalAi) ready.push('api')
  return ready
}
