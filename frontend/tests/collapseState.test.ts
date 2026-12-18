// Run with: node --test tests/collapseState.test.ts
import test from 'node:test'
import assert from 'node:assert/strict'
import { initialOpen } from '../src/collapseState.ts'

test('short lists start open and long ones collapsed', () => {
  assert.equal(initialOpen(null, undefined, 6), true)
  assert.equal(initialOpen(null, undefined, 7), false)
})
test('the remembered state wins over the default', () => {
  assert.equal(initialOpen(false, true, 1), false)
  assert.equal(initialOpen(true, undefined, 50), true)
})
test('an explicit default wins over the count', () => {
  assert.equal(initialOpen(null, false, 1), false)
})
