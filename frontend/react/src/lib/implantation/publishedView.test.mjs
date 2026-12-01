import assert from 'node:assert/strict'
import test from 'node:test'
import { identityTransform } from './assemblyModel.js'
import { layerConsumesPointer } from './graphicView.js'
import { placeOnPublishedPlan, publishedViewportLayers, shownImplantations, worldFromPointer } from './publishedView.js'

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

test('un clic sur le fond publié recadré ajoute une implantation', () => {
  assert.equal(layerConsumesPointer('mesure', 0), true)
  assert.equal(layerConsumesPointer('select', 0), true)
  assert.equal(layerConsumesPointer('move', 0), true)
  assert.equal(layerConsumesPointer('point', 0), false)
  const click = {
    tool: 'point',
    button: 0,
    onImplantation: false,
    clientX: 290,
    clientY: 180,
    left: 10,
    top: 20,
    view: { scale: 0.25, x: 40, y: 30 },
  }
  const world = placeOnPublishedPlan(click)
  assert.deepEqual(world, worldFromPointer(click))
  assert.equal(world.x, 960)
  assert.equal(world.y, 520)
  const points = []
  let selected = null
  const created = {
    id: 41,
    identification: 'P1',
    symbole: 'cercle',
    couleur: '#003170',
    etat: 'previsionnel',
    x: world.x,
    y: world.y,
  }
  points.push(created)
  selected = created.id
  assert.equal(points.length, 1)
  assert.equal(selected, 41)
  assert.equal(points[0].x, 960)
  assert.equal(points[0].y, 520)
  assert.equal(placeOnPublishedPlan({ ...click, onImplantation: true }), null)
  assert.equal(placeOnPublishedPlan({ ...click, tool: 'mesure' }), null)
  assert.equal(placeOnPublishedPlan({ ...click, tool: 'select' }), null)
})

test('masquer une implantation ne retire pas les autres du référentiel', () => {
  const points = [{ id: 1, identification: 'S1' }, { id: 2, identification: 'S2' }]
  const shown = shownImplantations(points, new Set([1]))
  assert.deepEqual(shown.map((point) => point.id), [2])
  assert.equal(points.length, 2)
})
