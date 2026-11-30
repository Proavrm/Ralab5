import assert from 'node:assert/strict'
import test from 'node:test'
import {
  addLayer,
  assemblyBounds,
  createAssembly,
  createEditHistory,
  createGroup,
  dissolveGroup,
  effectiveCrop,
  encodeAffine,
  isAssemblyDirty,
  layerMatrix,
  noteContentSize,
  nextPositiveScale,
  nudgeSelection,
  setLayerSelection,
  pushEdit,
  redoEdit,
  resetLayerCrop,
  resetLayerTransform,
  setLayerCrop,
  translateLayers,
  undoEdit,
  updateGroup,
  updateGroupTransform,
  updateLayer,
  updateLayerTransform,
  worldMatrix,
} from './assemblyModel.js'
import { previewPixelSize } from './rasterPreview.js'

function close(actual, expected, epsilon = 1e-6) {
  assert.ok(Math.abs(actual - expected) < epsilon, `${actual} ≠ ${expected}`)
}

function sameMatrix(left, right) {
  for (const key of ['a', 'b', 'c', 'd', 'e', 'f']) close(left[key], right[key])
}

function prepared(name, width = 6740, height = 4768) {
  let assembly = createAssembly()
  assembly = addLayer(assembly, { documentKey: name, name, kind: 'image', src: `Plans/2026-RA-023/${name}`, family: 'plan' })
  assembly = noteContentSize(assembly, assembly.layers[0].id, width, height)
  return assembly
}

test('une échelle différenciée et le cisaillement de composition font le tour de la matrice', () => {
  let assembly = prepared('PL1.png', 400, 200)
  const id = assembly.layers[0].id
  assembly = updateLayerTransform(assembly, id, { sx: 2, sy: 0.5, rotation: 30 })
  assembly = { ...assembly, selection: { kind: 'layer', ids: [id] } }
  assembly = createGroup(assembly, 'Groupe')
  assembly = updateGroupTransform(assembly.groups[0] ? assembly : assembly, assembly.groups[0].id, { sx: 1.4, sy: 0.8, rotation: 20 })
  const world = worldMatrix(assembly.layers[0], assembly.groups[0])
  const encoded = encodeAffine(world, { cx: 10, cy: 10 })
  sameMatrix(layerMatrix(encoded), world)
  assembly = dissolveGroup(assembly, assembly.groups[0].id)
  sameMatrix(worldMatrix(assembly.layers[0], null), world)
  assert.equal(hasShearOrStretch(assembly.layers[0].transform), true)
})

test('une matrice singulière est refusée', () => {
  let assembly = prepared('PL1.png', 100, 80)
  const id = assembly.layers[0].id
  const refused = updateLayerTransform(assembly, id, { scale: 0 })
  assert.equal(refused.layers[0].transform.scale, 1)
  assert.equal(encodeAffine({ a: 0, b: 0, c: 0, d: 0, e: 0, f: 0 }, { cx: 0, cy: 0 }), null)
})

test('le recadrage conserve les coordonnées natives et la position visuelle', () => {
  let assembly = prepared('20301_PRO-DCE_PLA_Revetements-PL1_C.png')
  const id = assembly.layers[0].id
  assembly = updateLayerTransform(assembly, id, { tx: 40, ty: -15, rotation: 8, scale: 1.1 })
  const before = worldMatrix(assembly.layers[0], null)
  const sample = { x: 1200, y: 900 }
  const world = {
    x: before.a * sample.x + before.c * sample.y + before.e,
    y: before.b * sample.x + before.d * sample.y + before.f,
  }
  assembly = setLayerCrop(assembly, id, { x: 180, y: 220, width: 4200, height: 2600 })
  const after = worldMatrix(assembly.layers[0], null)
  sameMatrix(before, after)
  close(after.a * sample.x + after.c * sample.y + after.e, world.x)
  close(after.b * sample.x + after.d * sample.y + after.f, world.y)
  assert.deepEqual(assembly.layers[0].crop, { x: 180, y: 220, width: 4200, height: 2600 })
  const bounds = assemblyBounds(assembly)
  assert.ok(bounds.maxX - bounds.minX < 6740 * 1.1)
  assembly = resetLayerCrop(assembly, id)
  assert.equal(assembly.layers[0].crop, null)
  assert.deepEqual(effectiveCrop(assembly.layers[0]), { x: 0, y: 0, width: 6740, height: 4768 })
})

test('la même feuille accepte des recadrages distincts sur PL1 à PL4', () => {
  const names = [
    '20301_PRO-DCE_PLA_Revetements-PL1_C.png',
    '20302_PRO-DCE_PLA_Revetements-PL2_C.png',
    '20303_PRO-DCE_PLA_Revetements-PL3_C.png',
    '20304_PRO-DCE_PLA_Revetements-PL4_C.png',
  ]
  const windows = [
    { x: 160, y: 140, width: 3900, height: 2100 },
    { x: 300, y: 2300, width: 3600, height: 1800 },
    { x: 4200, y: 180, width: 2200, height: 3000 },
    { x: 200, y: 200, width: 5000, height: 3200 },
  ]
  let assembly = createAssembly()
  for (const name of names) {
    assembly = addLayer(assembly, { documentKey: name, name, kind: 'image', src: `Plans/2026-RA-023/${name}`, family: 'plan', documentId: 501, version: 'C' })
    assembly = noteContentSize(assembly, assembly.layers.at(-1).id, 6740, 4768)
  }
  assembly = addLayer(assembly, {
    documentKey: names[0],
    name: 'PL1 cartouche',
    kind: 'image',
    src: `Plans/2026-RA-023/${names[0]}`,
    family: 'plan',
    documentId: 501,
    version: 'C',
  })
  assembly = noteContentSize(assembly, assembly.layers.at(-1).id, 6740, 4768)
  assembly.layers.slice(0, 4).forEach((layer, index) => {
    assembly = setLayerCrop(assembly, layer.id, windows[index])
  })
  assembly = setLayerCrop(assembly, assembly.layers[4].id, { x: 5200, y: 3900, width: 1400, height: 700 })
  assert.equal(assembly.layers[0].src, assembly.layers[4].src)
  assert.notDeepEqual(assembly.layers[0].crop, assembly.layers[4].crop)
  assert.equal(assembly.layers[0].sourceDocumentId, 501)
  assert.equal(assembly.layers[0].sourceVersion, 'C')
  assert.equal(assembly.layers[0].transform.tx, 0)
  const preview = previewPixelSize(6740, 4768, 1400 / 6740)
  assert.ok(preview.width < 6740)
  assert.ok(preview.width >= 1600)
})

test('le verrou bloque la géométrie du calque et du groupe', () => {
  let assembly = prepared('PL2.png', 300, 180)
  const id = assembly.layers[0].id
  assembly = updateLayer(assembly, id, { locked: true })
  assembly = updateLayerTransform(assembly, id, { tx: 25 })
  assembly = setLayerCrop(assembly, id, { x: 10, y: 10, width: 40, height: 40 })
  assembly = resetLayerTransform(assembly, id)
  assert.equal(assembly.layers[0].transform.tx, 0)
  assert.equal(assembly.layers[0].crop, null)
  assembly = updateLayer(assembly, id, { locked: false, opacity: 0.4 })
  assert.equal(assembly.layers[0].opacity, 0.4)
  assembly = { ...assembly, selection: { kind: 'layer', ids: [id] } }
  assembly = createGroup(assembly, 'Groupe')
  assembly = updateGroup(assembly, assembly.groups[0].id, { locked: true })
  assembly = updateGroupTransform(assembly, assembly.groups[0].id, { tx: 12 })
  assembly = translateLayers(assembly, [id], 9, 0)
  assembly = nudgeSelection({ ...assembly, selection: { kind: 'group', ids: [assembly.groups[0].id] } }, { dx: 5 })
  assert.equal(assembly.groups[0].transform.tx, 0)
  assert.equal(assembly.layers[0].transform.tx, 0)
  const kept = dissolveGroup(assembly, assembly.groups[0].id)
  assert.equal(kept.groups.length, 1)
})

test('une saisie numérique ne dépend pas du zoom et l’historique annule un geste entier', () => {
  let assembly = prepared('PL3.png', 200, 100)
  const id = assembly.layers[0].id
  assembly = { ...assembly, selection: { kind: 'layer', ids: [id] } }
  let history = createEditHistory(assembly)
  const before = assembly
  assembly = nudgeSelection(assembly, { dx: 4, dy: -2 })
  assembly = nudgeSelection(assembly, { dx: 4, dy: -2 })
  history = pushEdit(history, before, assembly)
  assert.equal(assembly.layers[0].transform.tx, 8)
  assert.equal(isAssemblyDirty(history, assembly), true)
  const undone = undoEdit(history, assembly)
  assert.equal(undone.assembly.layers[0].transform.tx, 0)
  const redone = redoEdit(undone.history, undone.assembly)
  assert.equal(redone.assembly.layers[0].transform.tx, 8)
  const replaced = pushEdit(undone.history, undone.assembly, nudgeSelection(undone.assembly, { rotation: 3 }))
  assert.equal(replaced.future.length, 0)
  const snapshot = JSON.stringify(history.past[0])
  assert.equal(snapshot.includes('data:image'), false)
  assert.equal(snapshot.includes(assembly.layers[0].src), true)
})

test('l’échelle diminue sous 1 sans inverser le calque ni le groupe', () => {
  let assembly = prepared('PL1.png', 400, 200)
  const id = assembly.layers[0].id
  assembly = { ...assembly, selection: { kind: 'layer', ids: [id] } }
  assembly = nudgeSelection(assembly, { scaleDelta: -0.4 })
  assert.equal(assembly.layers[0].transform.scale, 0.6)
  assembly = nudgeSelection(assembly, { scaleDelta: -1 })
  assert.equal(assembly.layers[0].transform.scale, nextPositiveScale(0.6, -1))
  assert.ok(assembly.layers[0].transform.scale > 0)
  const matrix = layerMatrix(assembly.layers[0].transform)
  assert.ok(matrix.a * matrix.d - matrix.b * matrix.c > 0)
  assembly = setLayerSelection(assembly, [id])
  assembly = createGroup(assembly, 'Plans')
  assembly = nudgeSelection(assembly, { scaleDelta: -0.25 })
  assert.ok(assembly.groups[0].transform.scale > 0)
  assert.ok(assembly.groups[0].transform.scale < 1)
})

test('la case générale sélectionne ou retire tous les calques', () => {
  let assembly = prepared('PL1.png', 100, 80)
  assembly = addLayer(assembly, { documentKey: 'PL2.png', name: 'PL2', kind: 'image', src: 'Plans/2026-RA-023/PL2.png', family: 'plan' })
  const ids = assembly.layers.map((layer) => layer.id)
  assembly = setLayerSelection(assembly, ids)
  assert.equal(assembly.selection.ids.length, 2)
  assembly = setLayerSelection(assembly, [ids[0]])
  assert.deepEqual(assembly.selection.ids, [ids[0]])
  assembly = setLayerSelection(assembly, [])
  assert.equal(assembly.selection.kind, 'none')
})

function hasShearOrStretch(transform) {
  return transform.sx !== undefined || transform.sy !== undefined || transform.shear !== undefined
}
