// Run with: node --test tests/alertRelevance.test.ts
import test from 'node:test'
import assert from 'node:assert/strict'
import { isAlertSettled } from '../src/alertRelevance.ts'

const app = (id: string, status: string) => ({ id, status }) as never
const batch = (id: string, status: string, pause_reason: string | null) => ({ id, status, pause_reason }) as never

test('a review alert settles once the decision is taken', () => {
  const alert = { kind: 'batch_awaiting_review', values: { job_id: 'a' } }
  assert.equal(isAlertSettled(alert, [app('a', 'awaiting_review')], []), false)
  assert.equal(isAlertSettled(alert, [app('a', 'queued')], []), true)
  assert.equal(isAlertSettled(alert, [], []), true)
})

test('an attention alert settles when the application no longer needs attention', () => {
  const alert = { kind: 'batch_needs_attention', values: { job_id: 'a' } }
  assert.equal(isAlertSettled(alert, [app('a', 'needs_attention')], []), false)
  assert.equal(isAlertSettled(alert, [app('a', 'skipped')], []), true)
})

test('a daily limit alert settles when the batch is no longer held by the limit', () => {
  const alert = { kind: 'batch_daily_limit', values: { batch_id: 'b' } }
  assert.equal(isAlertSettled(alert, [], [batch('b', 'paused', 'daily_limit')]), false)
  assert.equal(isAlertSettled(alert, [], [batch('b', 'running', null)]), true)
})

test('other kinds stay until dismissed', () => {
  assert.equal(isAlertSettled({ kind: 'search_finished', values: { count: 3 } }, [], []), false)
  assert.equal(isAlertSettled({ kind: 'batch_finished', values: { batch_id: 'b' } }, [], []), false)
})
