// Run with: node --test tests/aiProviders.test.ts
import test from 'node:test'
import assert from 'node:assert/strict'
import { configuredProviders } from '../src/aiProviders.ts'

const agent = (version: string | null, logged_in: boolean, problem: string | null = null) => ({ version, logged_in, problem })
const diagnostics = (created: string, claude: ReturnType<typeof agent>, codex: ReturnType<typeof agent>) =>
  ({ type: 'diagnostics', created, result: { os: 'linux', agents: { claude, codex } } }) as never
const saved = { base_url: 'http://localhost:1234/v1', model: 'm', has_api_key: false }

test('unknown until diagnostics and the external AI are loaded', () => {
  assert.equal(configuredProviders([], null), null)
  assert.equal(configuredProviders([diagnostics('1', agent('1', true), agent(null, false))], undefined), null)
})

test('only agents with version, session and no problem count', () => {
  const tasks = [diagnostics('1', agent('1.0', true), agent('2.0', false))]
  assert.deepEqual(configuredProviders(tasks, null), ['claude'])
  assert.deepEqual(configuredProviders([diagnostics('1', agent('1.0', true, 'broken'), agent(null, true))], null), [])
})

test('external AI counts when a connection is saved', () => {
  assert.deepEqual(configuredProviders([diagnostics('1', agent(null, false), agent('2', true))], saved), ['codex', 'api'])
})

test('the latest result wins and unfinished checks are ignored', () => {
  const tasks = [
    diagnostics('2', agent('1', false), agent('2', true)),
    diagnostics('1', agent('1', true), agent('2', false)),
    { type: 'diagnostics', created: '3', result: null } as never,
  ]
  assert.deepEqual(configuredProviders(tasks, null), ['codex'])
})
