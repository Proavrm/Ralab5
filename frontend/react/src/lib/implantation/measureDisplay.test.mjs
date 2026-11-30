import assert from 'node:assert/strict'
import test from 'node:test'
import {
  addCalageMark,
  applyCalagePreview,
  calculateCalage,
  configureCalage,
  solveCalage,
  updateCalageMark,
} from './assemblyCalage.js'
import { addLayer, createAssembly, noteContentSize } from './assemblyModel.js'
import { angleArc, formatWorkingDistance, measureFigure, screenConstant } from './measureDisplay.js'

function assembly() {
  let next = createAssembly()
  next = addLayer(next, { documentKey: 'pl1', name: 'PL1', kind: 'image', src: 'Plans/PL1.png', family: 'plan' })
  return noteContentSize(next, next.layers[0].id, 1000, 800)
}

function marked(pairs) {
  const layerId = assembly().layers[0].id
  let next = configureCalage(assembly(), { mobileKind: 'layer', mobileId: layerId, method: 'similitude', referenceLayerId: null })
  for (const pair of pairs) {
    next = addCalageMark(next, { sourceLayerId: layerId, role: 'calcul', targetOrigin: 'saisie', ...pair })
  }
  return next
}

test('un repère de contrôle ne change pas la transformation calculée', () => {
  const base = marked([
    { sourceX: 0, sourceY: 0, targetX: 5, targetY: 0 },
    { sourceX: 10, sourceY: 0, targetX: 25, targetY: 0 },
  ])
  const alone = solveCalage(base)
  const withControl = solveCalage(addCalageMark(base, {
    sourceLayerId: base.layers[0].id,
    sourceX: 0,
    sourceY: 40,
    targetX: 80,
    targetY: 80,
    role: 'controle',
    targetOrigin: 'saisie',
  }))
  assert.equal(withControl.report.used, 2)
  assert.equal(withControl.report.control, 1)
  assert.equal(withControl.report.marks.filter((row) => row.role === 'controle').length, 1)
  for (const key of ['a', 'b', 'c', 'd', 'e', 'f']) {
    assert.ok(Math.abs(alone.matrix[key] - withControl.matrix[key]) < 1e-8)
  }
})

test('changer le rôle invalide le calcul précédent', () => {
  let next = marked([
    { sourceX: 0, sourceY: 0, targetX: 4, targetY: 0 },
    { sourceX: 10, sourceY: 0, targetX: 24, targetY: 0 },
  ])
  next = applyCalagePreview(calculateCalage(next).assembly)
  assert.equal(next.calage.quality.state, 'calculee')
  next = updateCalageMark(next, next.calage.marks[1].id, { role: 'controle' })
  assert.equal(next.calage.marks[1].role, 'controle')
  assert.equal(next.calage.quality.state, 'non_evaluee')
  assert.equal(next.calage.quality.report, null)
  assert.equal(next.calage.preview, null)
  assert.equal(solveCalage(next).ok, false)
})

test('la mesure dessine les points, la distance et l’angle dans le référentiel de travail', () => {
  const two = measureFigure([{ x: 0, y: 0 }, { x: 30, y: 40 }])
  assert.deepEqual(two.points.map((point) => point.id), ['P1', 'P2'])
  assert.equal(two.segments.length, 1)
  assert.equal(two.distance, 50)
  assert.equal(two.angle, null)
  assert.equal(formatWorkingDistance(two.distance, null), '50 px')
  assert.equal(formatWorkingDistance(two.distance, 0.25), '12.5 m')
  const three = measureFigure([{ x: 0, y: 10 }, { x: 0, y: 0 }, { x: 10, y: 0 }])
  assert.equal(three.segments.length, 2)
  assert.equal(three.segments[1].distance, true)
  assert.equal(Math.round(three.angle.degrees), -90)
  const arc = angleArc(three.angle.vertex, three.angle.from, three.angle.to, screenConstant(2, 18))
  assert.match(arc.d, /^M /)
  assert.equal(screenConstant(2, 18) * 2, 18)
  const preview = measureFigure([{ x: 0, y: 0 }], { cursor: { x: 10, y: 0 } })
  assert.equal(preview.preview.distance, 10)
  assert.equal(measureFigure([{ x: 0, y: 0 }, { x: 1, y: 0 }, { x: 1, y: 1 }], { cursor: { x: 4, y: 4 } }).preview, null)
})
