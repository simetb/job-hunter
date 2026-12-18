// Run with: node --test tests/pacing.test.ts
import test from 'node:test'
import assert from 'node:assert/strict'
import { arePacingsValid, isPacingValid, withPacing } from '../src/pacing.ts'
import { LINKEDIN_PACING, OTHER_PACING, pacingFor, pacingKey } from '../src/pacing.ts'

const job = (url: string) => ({ url }) as never
const prefs = (...domains: string[]) => ({ portals: domains.map((domain) => ({ name: domain, domain })) })

test('the pacing key is the person’s portal, then LinkedIn, then other', () => {
  assert.equal(pacingKey(job('https://www.infojobs.net/oferta/1'), prefs('infojobs.net')), 'infojobs.net')
  assert.equal(pacingKey(job('https://www.linkedin.com/jobs/view/123456/'), prefs('infojobs.net')), 'linkedin.com')
  assert.equal(pacingKey(job('https://careers.acme.com/jobs/1'), prefs('infojobs.net')), 'other')
  assert.equal(pacingKey(job('not a url'), prefs()), 'other')
  // A host that merely ends with the same letters is not the portal.
  assert.equal(pacingKey(job('https://notlinkedin.com/jobs'), prefs()), 'other')
})

test('a portal without an entry uses LinkedIn defaults or the general one', () => {
  const pacing = { portals: { 'infojobs.net': { min_minutes: 1, max_minutes: 3, daily_cap: null } }, other: OTHER_PACING }
  assert.deepEqual(pacingFor('infojobs.net', pacing), pacing.portals['infojobs.net'])
  assert.deepEqual(pacingFor('linkedin.com', pacing), LINKEDIN_PACING)
  assert.deepEqual(pacingFor('other', pacing), OTHER_PACING)
  assert.deepEqual(pacingFor('indeed.com', pacing), OTHER_PACING)
})

test('validation mirrors the backend', () => {
  assert.ok(isPacingValid(LINKEDIN_PACING))
  assert.ok(isPacingValid({ min_minutes: 1, max_minutes: 240, daily_cap: 500 }))
  assert.ok(!isPacingValid({ min_minutes: 0, max_minutes: 2, daily_cap: null }))
  assert.ok(!isPacingValid({ min_minutes: 5, max_minutes: 4, daily_cap: null }))
  assert.ok(!isPacingValid({ min_minutes: 1, max_minutes: 241, daily_cap: null }))
  assert.ok(!isPacingValid({ min_minutes: 1, max_minutes: 2, daily_cap: 0 }))
  assert.ok(!isPacingValid({ min_minutes: 1, max_minutes: 2, daily_cap: 501 }))
  assert.ok(!isPacingValid({ min_minutes: 1.5, max_minutes: 2, daily_cap: null }))
})

test('withPacing sets one key and keeps the rest', () => {
  const base = { portals: { 'linkedin.com': LINKEDIN_PACING }, other: OTHER_PACING }
  const changed = withPacing(base, 'infojobs.net', { min_minutes: 2, max_minutes: 4, daily_cap: 10 })
  assert.deepEqual(changed.portals['linkedin.com'], LINKEDIN_PACING)
  assert.equal(changed.portals['infojobs.net'].daily_cap, 10)
  assert.deepEqual(withPacing(base, 'other', { min_minutes: 2, max_minutes: 3, daily_cap: null }).other.max_minutes, 3)
  assert.ok(arePacingsValid(changed, ['linkedin.com', 'infojobs.net', 'other']))
  assert.ok(!arePacingsValid(withPacing(base, 'other', { min_minutes: 9, max_minutes: 3, daily_cap: null }), ['other']))
})
