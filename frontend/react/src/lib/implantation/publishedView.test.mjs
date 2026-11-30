import assert from 'node:assert/strict'
import test from 'node:test'
import { worldFromPointer } from './publishedView.js'

test('les coordonnées d’un point ne changent pas avec le zoom', () => {
  const wide = worldFromPointer({ clientX: 210, clientY: 120, left: 0, top: 0, view: { scale: 2, x: 10, y: 20 } })
  const close = worldFromPointer({ clientX: 430, clientY: 220, left: 0, top: 0, view: { scale: 4, x: 30, y: 20 } })
  assert.equal(wide.x, 100)
  assert.equal(wide.y, 50)
  assert.equal(close.x, 100)
  assert.equal(close.y, 50)
})
