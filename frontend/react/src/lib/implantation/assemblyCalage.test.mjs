import assert from 'node:assert/strict'
import test from 'node:test'
import {
  addLayer,
  createAssembly,
  createEditHistory,
  createGroup,
  noteContentSize,
  pushEdit,
  setLayerCrop,
  undoEdit,
  updateGroupTransform,
  updateLayer,
  updateLayerTransform,
  worldMatrix,
} from './assemblyModel.js'
import {
  addCalageMark,
  applyCalagePreview,
  calculateCalage,
  checkMetricCalibration,
  configureCalage,
  metricDirectionalCaution,
  metricLength,
  setMetricCalibration,
  solveCalage,
  validateCalageControl,
} from './assemblyCalage.js'
import { transformPoint } from './assemblyModel.js'

function close(actual, expected, epsilon = 1e-5) {
  assert.ok(Math.abs(actual - expected) < epsilon, `${actual} ≠ ${expected}`)
}

function base(name = '20301_PRO-DCE_PLA_Revetements-PL1_C.png') {
  let assembly = createAssembly()
  assembly = addLayer(assembly, {
    documentKey: name,
    name,
    kind: 'image',
    src: `Plans/2026-RA-023/${name}`,
    family: 'plan',
    documentId: null,
  })
  return noteContentSize(assembly, assembly.layers[0].id, 6740, 4768)
}

function marked(assembly, method, pairs, extra = {}) {
  const layerId = extra.mobileId || assembly.layers[0].id
  let next = configureCalage(assembly, { mobileKind: extra.mobileKind || 'layer', mobileId: layerId, method, referenceLayerId: extra.referenceLayerId || null })
  for (const pair of pairs) {
    next = addCalageMark(next, { sourceLayerId: pair.sourceLayerId || layerId, role: 'calcul', targetOrigin: 'saisie', ...pair })
  }
  return next
}

test('une translation exacte aligne le repère et ne démontre pas la précision', () => {
  const assembly = marked(base(), 'translation', [{ sourceX: 0, sourceY: 0, targetX: 12, targetY: -4 }])
  const solved = solveCalage(assembly)
  assert.equal(solved.ok, true)
  assert.equal(solved.report.demonstrative, false)
  close(solved.report.rmsCalcul, 0)
  const applied = applyCalagePreview(calculateCalage(assembly).assembly)
  const point = transformPoint(worldMatrix(applied.layers[0], null), 0, 0)
  close(point.x, 12)
  close(point.y, -4)
})

test('une transformation rigide distingue des distances compatibles et incompatibles', () => {
  const compatible = solveCalage(marked(base(), 'rigide', [
    { sourceX: 0, sourceY: 0, targetX: 0, targetY: 0 },
    { sourceX: 10, sourceY: 0, targetX: 0, targetY: 10 },
  ]))
  assert.equal(compatible.ok, true)
  close(compatible.report.rmsCalcul, 0)
  const incompatible = solveCalage(marked(base(), 'rigide', [
    { sourceX: 0, sourceY: 0, targetX: 0, targetY: 0 },
    { sourceX: 10, sourceY: 0, targetX: 0, targetY: 5 },
  ]))
  assert.equal(incompatible.ok, true)
  assert.ok(incompatible.report.rmsCalcul > 1)
  close(Math.hypot(incompatible.matrix.a, incompatible.matrix.b), 1)
})

test('une similitude exacte a un résidu nul non démonstratif', () => {
  const solved = solveCalage(marked(base(), 'similitude', [
    { sourceX: 0, sourceY: 0, targetX: 0, targetY: 0 },
    { sourceX: 10, sourceY: 0, targetX: 0, targetY: 20 },
  ]))
  assert.equal(solved.ok, true)
  close(solved.report.rmsCalcul, 0)
  assert.equal(solved.report.demonstrative, false)
  assert.equal(solved.report.adjustment, 'minimal')
  assert.ok(solved.report.note)
})

test('une similitude par moindres carrés répartit le résidu', () => {
  const solved = solveCalage(marked(base(), 'similitude', [
    { sourceX: 0, sourceY: 0, targetX: 0, targetY: 0 },
    { sourceX: 10, sourceY: 0, targetX: 20, targetY: 0 },
    { sourceX: 0, sourceY: 10, targetX: 1, targetY: 21 },
  ]))
  assert.equal(solved.ok, true)
  assert.equal(solved.report.demonstrative, true)
  assert.equal(solved.report.adjustment, 'surabondant')
  assert.ok(solved.report.rmsCalcul > 0)
  assert.equal(solved.report.note, '')
})

test('une transformation affine exacte et une configuration dégénérée', () => {
  const exact = solveCalage(marked(base(), 'affine', [
    { sourceX: 0, sourceY: 0, targetX: 1, targetY: 2 },
    { sourceX: 10, sourceY: 0, targetX: 14, targetY: 2 },
    { sourceX: 0, sourceY: 10, targetX: 1, targetY: 8 },
  ]))
  assert.equal(exact.ok, true)
  close(exact.report.rmsCalcul, 0)
  assert.equal(exact.report.demonstrative, false)
  assert.ok(exact.report.warning)
  const collinear = solveCalage(marked(base(), 'affine', [
    { sourceX: 0, sourceY: 0, targetX: 0, targetY: 0 },
    { sourceX: 5, sourceY: 0, targetX: 8, targetY: 1 },
    { sourceX: 9, sourceY: 0, targetX: 12, targetY: 2 },
  ]))
  assert.equal(collinear.ok, false)
  assert.equal(collinear.reason, 'degenere')
  const reflected = solveCalage(marked(base(), 'affine', [
    { sourceX: 0, sourceY: 0, targetX: 0, targetY: 0 },
    { sourceX: 4, sourceY: 0, targetX: 4, targetY: 0 },
    { sourceX: 0, sourceY: 4, targetX: 0, targetY: -4 },
  ]))
  assert.equal(reflected.ok, false)
  assert.equal(reflected.reason, 'orientation')
})

test('les repères de contrôle restent hors du calcul', () => {
  let assembly = marked(base(), 'similitude', [
    { sourceX: 0, sourceY: 0, targetX: 5, targetY: 0 },
    { sourceX: 10, sourceY: 0, targetX: 25, targetY: 0 },
  ])
  assembly = addCalageMark(assembly, {
    sourceLayerId: assembly.layers[0].id,
    sourceX: 0,
    sourceY: 10,
    targetX: 5,
    targetY: 30,
    role: 'controle',
    targetOrigin: 'saisie',
  })
  const solved = solveCalage(assembly)
  assert.equal(solved.report.used, 2)
  assert.equal(solved.report.control, 1)
  assert.equal(solved.report.adjustment, 'minimal')
  assert.ok(solved.report.rmsControl > 0)
  const validated = validateCalageControl(applyCalagePreview(calculateCalage(assembly).assembly))
  assert.equal(validated.error, null)
  assert.equal(validated.assembly.calage.quality.state, 'validee_manuellement')
  const without = validateCalageControl(applyCalagePreview(calculateCalage(marked(base(), 'translation', [
    { sourceX: 0, sourceY: 0, targetX: 1, targetY: 1 },
  ])).assembly))
  assert.equal(without.error.reason, 'controle_absent')
})

test('la calibration métrique ne change pas les coordonnées natives', () => {
  let assembly = base()
  const before = { ...assembly.layers[0] }
  const calibrated = setMetricCalibration(assembly, { ax: 0, ay: 0, bx: 100, by: 0, realDistance: 25, origin: 'cote de projet fournie' })
  assembly = calibrated.assembly
  close(assembly.calage.calibration.factor, 0.25)
  close(assembly.calage.calibration.graphicDistance, 100)
  assembly = checkMetricCalibration(assembly, { cx: 0, cy: 0, dx: 40, dy: 0, expectedMeters: 10 }).assembly
  close(assembly.calage.calibration.check.predictedMeters, 10)
  close(assembly.calage.calibration.check.deltaMeters, 0)
  close(metricLength(assembly, 40), 10)
  assert.equal(assembly.layers[0].sourceX, before.sourceX)
  assert.equal(assembly.layers[0].transform.tx, 0)
  assert.equal(assembly.referential.calibrated, false)
  assembly = updateLayerTransform(assembly, assembly.layers[0].id, { sx: 2, sy: 0.5 })
  close(assembly.calage.calibration.factor, 0.25)
  close(metricLength(assembly, 40), 10)
  assert.equal(assembly.referential.calibrated, false)
  assert.equal(metricDirectionalCaution(assembly), true)
  const deformed = setMetricCalibration(assembly, { ax: 0, ay: 0, bx: 10, by: 0, realDistance: 5, origin: 'contrôle local' })
  close(deformed.assembly.calage.calibration.factor, 0.5)
  close(metricLength(deformed.assembly, 10), 5)
  assert.equal(deformed.assembly.referential.calibrated, false)
})

test('un groupe mobile conserve la disposition de ses calques', () => {
  let assembly = base('PL1.png')
  assembly = addLayer(assembly, { documentKey: 'PL2.png', name: 'PL2', kind: 'image', src: 'Plans/2026-RA-023/PL2.png', family: 'plan' })
  assembly = noteContentSize(assembly, assembly.layers[1].id, 400, 200)
  assembly = updateLayerTransform(assembly, assembly.layers[1].id, { tx: 30, ty: 12 })
  assembly = { ...assembly, selection: { kind: 'layer', ids: assembly.layers.map((layer) => layer.id) } }
  assembly = createGroup(assembly, 'Plans')
  const member = assembly.layers[1].transform.tx
  assembly = marked(assembly, 'similitude', [
    { sourceLayerId: assembly.layers[0].id, sourceX: 0, sourceY: 0, targetX: 0, targetY: 0 },
    { sourceLayerId: assembly.layers[0].id, sourceX: 10, sourceY: 0, targetX: 0, targetY: 20 },
  ], { mobileKind: 'group', mobileId: assembly.groups[0].id })
  assembly = applyCalagePreview(calculateCalage(assembly).assembly)
  assert.equal(assembly.layers[1].transform.tx, member)
  assert.equal(assembly.layers[0].transform.tx, 0)
  const origin = transformPoint(worldMatrix(assembly.layers[0], assembly.groups[0]), 0, 0)
  const side = transformPoint(worldMatrix(assembly.layers[0], assembly.groups[0]), 10, 0)
  close(origin.x, 0)
  close(origin.y, 0)
  close(side.x, 0)
  close(side.y, 20)
})

test('le verrou interdit le calage et le recadrage conserve les coordonnées natives', () => {
  let assembly = marked(base(), 'translation', [{ sourceX: 4, sourceY: 6, targetX: 8, targetY: 9 }])
  const native = { x: assembly.calage.marks[0].sourceX, y: assembly.calage.marks[0].sourceY }
  assembly = setLayerCrop(assembly, assembly.layers[0].id, { x: 100, y: 80, width: 1000, height: 800 })
  assert.equal(assembly.calage.marks[0].sourceX, native.x)
  assert.equal(assembly.calage.marks[0].sourceY, native.y)
  assert.equal(assembly.calage.marks[0].obsolete, false)
  assembly = updateLayer(assembly, assembly.layers[0].id, { locked: true })
  assert.equal(solveCalage(assembly).reason, 'verrouille')
  assert.equal(applyCalagePreview(assembly), assembly)
})

test('un calque dans un groupe transformé reçoit la matrice locale complémentaire', () => {
  let assembly = base('PL1.png')
  assembly = { ...assembly, selection: { kind: 'layer', ids: [assembly.layers[0].id] } }
  assembly = createGroup(assembly, 'Plans')
  assembly = updateGroupTransform(assembly, assembly.groups[0].id, { tx: 100 })
  assembly = marked(assembly, 'similitude', [
    { sourceX: 0, sourceY: 0, targetX: 100, targetY: 0 },
    { sourceX: 10, sourceY: 0, targetX: 120, targetY: 0 },
  ], { mobileId: assembly.layers[0].id })
  assembly = applyCalagePreview(calculateCalage(assembly).assembly)
  assert.equal(assembly.groups[0].transform.tx, 100)
  const origin = transformPoint(worldMatrix(assembly.layers[0], assembly.groups[0]), 0, 0)
  const side = transformPoint(worldMatrix(assembly.layers[0], assembly.groups[0]), 10, 0)
  close(origin.x, 100)
  close(origin.y, 0)
  close(side.x, 120)
  close(side.y, 0)
})

test('déplacer le calque de référence rend sa cible obsolète', () => {
  let assembly = base('PL1.png')
  assembly = addLayer(assembly, { documentKey: 'PL2.png', name: 'PL2', kind: 'image', src: 'Plans/2026-RA-023/PL2.png', family: 'plan' })
  assembly = noteContentSize(assembly, assembly.layers[1].id, 400, 200)
  const referenceId = assembly.layers[1].id
  assembly = marked(assembly, 'translation', [{
    sourceX: 0,
    sourceY: 0,
    targetX: 4,
    targetY: 5,
    targetOrigin: 'calque',
    targetLayerId: referenceId,
    targetNativeX: 4,
    targetNativeY: 5,
  }])
  assembly = updateLayerTransform(assembly, referenceId, { tx: 8 })
  assert.equal(assembly.calage.marks[0].obsolete, true)
  assert.equal(assembly.calage.marks[0].sourceX, 0)
  assert.equal(assembly.layers[0].sourceDocumentId, null)
})

test('appliquer un calage est annulable et un déplacement rend le contrôle obsolète', () => {
  let assembly = marked(base(), 'translation', [{ sourceX: 0, sourceY: 0, targetX: 7, targetY: 3 }])
  const history = createEditHistory(assembly)
  const before = assembly
  assembly = applyCalagePreview(calculateCalage(assembly).assembly)
  close(assembly.layers[0].transform.tx, 7)
  const edited = pushEdit(history, before, assembly)
  const undone = undoEdit(edited, assembly)
  close(undone.assembly.layers[0].transform.tx, 0)
  assembly = updateLayerTransform(assembly, assembly.layers[0].id, { tx: 15 })
  assert.equal(assembly.calage.quality.state, 'obsolete')
  assert.equal(assembly.layers[0].sourceDocumentId, null)
})
