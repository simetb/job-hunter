// Run with: node --test tests/tourPlacement.test.ts
import test from 'node:test'
import assert from 'node:assert/strict'
import { placePopover } from '../src/tourPlacement.ts'

const size = { width: 350, height: 200 }
const viewport = { width: 1200, height: 800 }

test('centered when there is no target', () => {
  assert.deepEqual(placePopover(null, size, viewport), { top: 300, left: 425 })
})

test('placed to the right of a sidebar target', () => {
  const place = placePopover({ top: 100, left: 20, width: 300, height: 40 }, size, viewport)
  assert.equal(place.left, 20 + 300 + 14)
})

test('below a target at the right edge, always inside the viewport', () => {
  const place = placePopover({ top: 50, left: 1000, width: 180, height: 40 }, size, viewport)
  assert.equal(place.top, 50 + 40 + 14)
  assert.ok(place.left >= 12 && place.left + size.width <= viewport.width - 12)
})

test('stays inside a small viewport', () => {
  const place = placePopover({ top: 0, left: 0, width: 400, height: 700 }, size, { width: 400, height: 720 })
  assert.ok(place.top >= 12 && place.top + size.height <= 720 - 12)
  assert.ok(place.left >= 12)
})
