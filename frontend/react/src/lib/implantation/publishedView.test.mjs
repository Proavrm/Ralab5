import assert from 'node:assert/strict'
import test from 'node:test'
import { identityTransform } from './assemblyModel.js'
import { publishedViewportLayers, worldFromPointer } from './publishedView.js'

test('les coordonnées d’un point ne changent pas avec le zoom', () => {
  const wide = worldFromPointer({ clientX: 210, clientY: 120, left: 0, top: 0, view: { scale: 2, x: 10, y: 20 } })
  const close = worldFromPointer({ clientX: 430, clientY: 220, left: 0, top: 0, view: { scale: 4, x: 30, y: 20 } })
  assert.equal(wide.x, 100)
  assert.equal(wide.y, 50)
  assert.equal(close.x, 100)
  assert.equal(close.y, 50)
})

test('le fond publié conserve le recadrage et ignore un calque masqué', () => {
  const layers = publishedViewportLayers({
    groups: [],
    layers: [
      {
        id: 'calque-1',
        visible: true,
        kind: 'image',
        crop: { x: 10, y: 20, width: 30, height: 40 },
        transform: identityTransform(50, 40),
        contentWidth: 100,
        contentHeight: 80,
        opacity: 1,
        order: 1,
        groupId: null,
      },
      {
        id: 'calque-2',
        visible: false,
        kind: 'image',
        transform: identityTransform(),
        contentWidth: 10,
        contentHeight: 10,
        opacity: 1,
        order: 2,
        groupId: null,
      },
    ],
  })
  assert.equal(layers.length, 1)
  assert.deepEqual(layers[0].crop, { x: 10, y: 20, width: 30, height: 40 })
  assert.equal(layers[0].contentWidth, 100)
})
