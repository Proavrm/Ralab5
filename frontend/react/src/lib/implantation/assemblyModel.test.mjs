import assert from 'node:assert/strict'
import test from 'node:test'
import {
  addLayer,
  addLayersToGroup,
  assemblyBounds,
  createAssembly,
  createEditHistory,
  createGroup,
  decomposeSimilarity,
  dissolveGroup,
  groupBounds,
  inverseMatrix,
  layerMatrix,
  multiplyMatrix,
  noteContentSize,
  pushEdit,
  removeLayersFromGroup,
  moveLayerOrder,
  resetLayerCrop,
  resetLayerTransform,
  setLayerCenter,
  setLayerCrop,
  similarityMatrix,
  transformPoint,
  translateGroups,
  translateLayers,
  undoEdit,
  updateGroupTransform,
  updateLayerTransform,
  worldMatrix,
} from './assemblyModel.js'
import { screenDeltaToAssembly } from './graphicView.js'

function close(actual, expected, epsilon = 1e-6) {
  assert.ok(Math.abs(actual - expected) < epsilon, `${actual} ≠ ${expected}`)
}

function sameMatrix(left, right) {
  for (const key of ['a', 'b', 'c', 'd', 'e', 'f']) close(left[key], right[key])
}

test('une similitude identité laisse le document à l’origine', () => {
  const matrix = similarityMatrix({ tx: 0, ty: 0, rotation: 0, scale: 1, cx: 40, cy: 20 })
  sameMatrix(matrix, { a: 1, b: 0, c: 0, d: 1, e: 0, f: 0 })
})

test('translation, rotation et échelle se composent autour du centre', () => {
  const matrix = similarityMatrix({ tx: 10, ty: -4, rotation: 90, scale: 2, cx: 5, cy: 5 })
  const point = transformPoint(matrix, 5, 5)
  close(point.x, 15)
  close(point.y, 1)
  const corner = transformPoint(matrix, 6, 5)
  close(corner.x, 15)
  close(corner.y, 3)
})

test('la composition de deux similitudes reste une similitude', () => {
  const group = similarityMatrix({ tx: 0, ty: 0, rotation: 20, scale: 1.5, cx: 0, cy: 0 })
  const layer = similarityMatrix({ tx: 0, ty: 0, rotation: 10, scale: 2, cx: 0, cy: 0 })
  const world = multiplyMatrix(group, layer)
  close(Math.hypot(world.a, world.b), 3)
  close((Math.atan2(world.b, world.a) * 180) / Math.PI, 30)
  close(world.a, world.d)
  close(world.b, -world.c)
  const back = multiplyMatrix(inverseMatrix(world), world)
  sameMatrix(back, { a: 1, b: 0, c: 0, d: 1, e: 0, f: 0 })
})

test('créer puis dissoudre un groupe ne déplace pas les calques', () => {
  let assembly = createAssembly()
  assembly = addLayer(assembly, { documentKey: 'pl1', name: 'PL1', kind: 'image', src: 'Plans/PL1.png', family: 'plan' })
  assembly = noteContentSize(assembly, assembly.layers[0].id, 200, 100)
  assembly = updateLayerTransform(assembly, assembly.layers[0].id, { tx: 30, ty: 12, rotation: 8, scale: 1.2 })
  const before = worldMatrix(assembly.layers[0], null)
  assembly = createGroup(assembly, 'Plans EXE')
  const grouped = worldMatrix(assembly.layers[0], assembly.groups[0])
  sameMatrix(before, grouped)
  assembly = updateGroupTransform(assembly, assembly.groups[0].id, { rotation: 15, tx: 40 })
  const moved = worldMatrix(assembly.layers[0], assembly.groups[0])
  assembly = dissolveGroup(assembly, assembly.groups[0].id)
  sameMatrix(moved, worldMatrix(assembly.layers[0], null))
  assert.equal(assembly.layers[0].groupId, null)
})

test('retirer un calque d’un groupe transformé conserve sa position', () => {
  let assembly = createAssembly()
  assembly = addLayer(assembly, { documentKey: 'pl1', name: 'PL1', kind: 'image', src: 'a.png', family: 'plan' })
  assembly = addLayer(assembly, { documentKey: 'pl2', name: 'PL2', kind: 'image', src: 'b.png', family: 'plan' })
  assembly = noteContentSize(assembly, assembly.layers[0].id, 100, 80)
  assembly = noteContentSize(assembly, assembly.layers[1].id, 100, 80)
  assembly = updateLayerTransform(assembly, assembly.layers[1].id, { tx: 50 })
  assembly = { ...assembly, selection: { kind: 'layer', ids: assembly.layers.map((layer) => layer.id) } }
  assembly = createGroup(assembly, 'Groupe')
  assembly = translateGroups(assembly, [assembly.groups[0].id], 12, -7)
  const kept = worldMatrix(assembly.layers[1], assembly.groups[0])
  assembly = removeLayersFromGroup(assembly, [assembly.layers[1].id])
  sameMatrix(kept, worldMatrix(assembly.layers[1], null))
  assert.equal(assembly.layers[0].groupId, assembly.groups[0].id)
})

test('ajouter un calque à un groupe déjà transformé ne le fait pas sauter', () => {
  let assembly = createAssembly()
  assembly = addLayer(assembly, { documentKey: 'pl1', name: 'PL1', kind: 'image', src: 'a.png', family: 'plan' })
  assembly = noteContentSize(assembly, assembly.layers[0].id, 80, 40)
  assembly = createGroup(assembly, 'Groupe')
  assembly = updateGroupTransform(assembly, assembly.groups[0].id, { rotation: 25, scale: 1.1, tx: 15 })
  assembly = addLayer(assembly, { documentKey: 'pl2', name: 'PL2', kind: 'image', src: 'b.png', family: 'plan' })
  const added = assembly.layers[1]
  assembly = updateLayerTransform(assembly, added.id, { tx: 20, ty: 5, rotation: -6 })
  const before = worldMatrix(assembly.layers.find((layer) => layer.id === added.id), null)
  assembly = addLayersToGroup(assembly, assembly.groups[0].id, [added.id])
  const after = worldMatrix(
    assembly.layers.find((layer) => layer.id === added.id),
    assembly.groups[0],
  )
  sameMatrix(before, after)
})

test('le même document peut former plusieurs calques et le zoom ne change pas la translation', () => {
  let assembly = createAssembly()
  assembly = addLayer(assembly, { documentKey: 'page-1', name: 'Page 1', kind: 'pdf', pageNumber: 1, src: 'plan.pdf', family: 'plan' })
  assembly = addLayer(assembly, { documentKey: 'page-1', name: 'Page 1 bis', kind: 'pdf', pageNumber: 1, src: 'plan.pdf', family: 'plan' })
  assert.equal(assembly.layers.length, 2)
  assert.notEqual(assembly.layers[0].id, assembly.layers[1].id)
  const transform = assembly.layers[0].transform
  const delta = screenDeltaToAssembly(20, -10, 2)
  close(delta.x, 10)
  close(delta.y, -5)
  assert.equal(transform.tx, 0)
  assert.equal(assembly.referential.calibrated, false)
})

test('les bornes suivent la transformation du groupe', () => {
  let assembly = createAssembly()
  assembly = addLayer(assembly, { documentKey: 'pl1', name: 'PL1', kind: 'image', src: 'a.png', family: 'plan' })
  assembly = noteContentSize(assembly, assembly.layers[0].id, 100, 50)
  assembly = createGroup(assembly, 'Groupe')
  assembly = translateGroups(assembly, [assembly.groups[0].id], 25, 0)
  const bounds = assemblyBounds(assembly)
  close(bounds.minX, 25)
  close(bounds.maxX, 125)
})

test('les quatre plans de Vienne restent indépendants puis suivent le groupe', () => {
  const names = [
    '20301_PRO-DCE_PLA_Revetements-PL1_C.png',
    '20302_PRO-DCE_PLA_Revetements-PL2_C.png',
    '20303_PRO-DCE_PLA_Revetements-PL3_C.png',
    '20304_PRO-DCE_PLA_Revetements-PL4_C.png',
  ]
  let assembly = createAssembly()
  for (const name of names) {
    assembly = addLayer(assembly, {
      documentKey: name,
      name,
      kind: 'image',
      src: `Plans/2026-RA-023/${name}`,
      family: 'plan',
    })
  }
  assert.equal(assembly.layers.length, 4)
  assembly.layers.forEach((layer, index) => {
    assembly = noteContentSize(assembly, layer.id, 1200, 800)
    assembly = updateLayerTransform(assembly, layer.id, { tx: index * 25, ty: index * -8, rotation: index * 3, scale: 1 })
  })
  const before = assembly.layers.map((layer) => worldMatrix(layer, null))
  screenDeltaToAssembly(30, 12, 2)
  assembly.layers.forEach((layer, index) => {
    assert.equal(layer.transform.tx, index * 25)
    assert.equal(layer.transform.rotation, index * 3)
  })
  assembly = { ...assembly, selection: { kind: 'layer', ids: assembly.layers.map((layer) => layer.id) } }
  assembly = createGroup(assembly, 'Plans Vienne')
  assembly.layers.forEach((layer, index) => sameMatrix(before[index], worldMatrix(layer, assembly.groups[0])))
  assembly = translateGroups(assembly, [assembly.groups[0].id], 18, -6)
  assembly = updateGroupTransform(assembly, assembly.groups[0].id, { scale: 0.8, rotation: 4 })
  const moved = assembly.layers.map((layer) => worldMatrix(layer, assembly.groups[0]))
  assembly = dissolveGroup(assembly, assembly.groups[0].id)
  assembly.layers.forEach((layer, index) => sameMatrix(moved[index], worldMatrix(layer, null)))
  assert.equal(assembly.referential.calibrated, false)
  assert.equal(assembly.referential.unit, 'px')
})

function cornerBounds(matrix, rect) {
  let minX = Infinity
  let minY = Infinity
  let maxX = -Infinity
  let maxY = -Infinity
  for (const [x, y] of [
    [rect.x, rect.y],
    [rect.x + rect.width, rect.y],
    [rect.x + rect.width, rect.y + rect.height],
    [rect.x, rect.y + rect.height],
  ]) {
    const point = transformPoint(matrix, x, y)
    minX = Math.min(minX, point.x)
    minY = Math.min(minY, point.y)
    maxX = Math.max(maxX, point.x)
    maxY = Math.max(maxY, point.y)
  }
  return { minX, minY, maxX, maxY }
}

test('le recadrage limite le cadre sans déplacer le contenu ni la matrice', () => {
  let assembly = createAssembly()
  assembly = addLayer(assembly, { documentKey: 'pl1', name: 'PL1', kind: 'image', src: 'a.png', family: 'plan' })
  const layerId = assembly.layers[0].id
  assembly = noteContentSize(assembly, layerId, 400, 200)
  assembly = updateLayerTransform(assembly, layerId, { rotation: 90, scale: 2, tx: 15, ty: -8 })
  assembly = createGroup(assembly, 'Plans')
  assembly = translateGroups(assembly, [assembly.groups[0].id], 30, 12)
  assembly = updateGroupTransform(assembly, assembly.groups[0].id, { rotation: 20, scale: 1.5 })
  const before = assembly.layers[0]
  const beforeMatrix = layerMatrix(before.transform)
  const kept = transformPoint(worldMatrix(before, assembly.groups[0]), 80, 50)
  assembly = setLayerCrop(assembly, layerId, { x: 40, y: 20, width: 120, height: 70 })
  const cropped = assembly.layers[0]
  sameMatrix(layerMatrix(cropped.transform), beforeMatrix)
  const after = transformPoint(worldMatrix(cropped, assembly.groups[0]), 80, 50)
  close(after.x, kept.x)
  close(after.y, kept.y)
  close(cropped.transform.cx, 100)
  close(cropped.transform.cy, 55)
  const visible = { x: 40, y: 20, width: 120, height: 70 }
  const world = worldMatrix(cropped, assembly.groups[0])
  const expected = cornerBounds(world, visible)
  const bounds = assemblyBounds(assembly)
  const grouped = groupBounds(assembly, assembly.groups[0].id)
  for (const box of [bounds, grouped]) {
    close(box.minX, expected.minX)
    close(box.minY, expected.minY)
    close(box.maxX, expected.maxX)
    close(box.maxY, expected.maxY)
  }
  const full = cornerBounds(world, { x: 0, y: 0, width: 400, height: 200 })
  assert.ok(full.maxX - full.minX > expected.maxX - expected.minX)

  assembly = setLayerCenter(assembly, layerId, 12, 18)
  const customMatrix = layerMatrix(assembly.layers[0].transform)
  assembly = setLayerCrop(assembly, layerId, { x: 60, y: 30, width: 80, height: 40 })
  sameMatrix(layerMatrix(assembly.layers[0].transform), customMatrix)
  close(assembly.layers[0].transform.cx, 12)
  close(assembly.layers[0].transform.cy, 18)

  assembly = resetLayerCrop(assembly, layerId)
  assert.equal(assembly.layers[0].crop, null)
  sameMatrix(layerMatrix(assembly.layers[0].transform), customMatrix)
  const restored = assemblyBounds(assembly)
  const fullBounds = cornerBounds(worldMatrix(assembly.layers[0], assembly.groups[0]), { x: 0, y: 0, width: 400, height: 200 })
  close(restored.minX, fullBounds.minX)
  close(restored.maxY, fullBounds.maxY)
})

test('annuler le recadrage restaure les limites et le centre par défaut', () => {
  let assembly = createAssembly()
  assembly = addLayer(assembly, { documentKey: 'pl1', name: 'PL1', kind: 'image', src: 'a.png', family: 'plan' })
  const layerId = assembly.layers[0].id
  assembly = noteContentSize(assembly, layerId, 400, 200)
  let history = createEditHistory(assembly)
  const before = assembly
  assembly = setLayerCrop(assembly, layerId, { x: 40, y: 20, width: 120, height: 70 })
  history = pushEdit(history, before, assembly)
  const undone = undoEdit(history, assembly)
  assert.equal(undone.assembly.layers[0].crop, null)
  close(undone.assembly.layers[0].transform.cx, 200)
  close(undone.assembly.layers[0].transform.cy, 100)
  assembly = setLayerCrop(undone.assembly, layerId, { x: 40, y: 20, width: 120, height: 70 })
  assembly = resetLayerTransform(assembly, layerId)
  close(assembly.layers[0].transform.cx, 100)
  close(assembly.layers[0].transform.cy, 55)
  close(assembly.layers[0].transform.rotation, 0)
  close(assembly.layers[0].transform.scale, 1)
})

test('monter un calque suit l’ordre affiché, même si deux ordres sont identiques', () => {
  let assembly = createAssembly()
  assembly = addLayer(assembly, { documentKey: 'a', name: 'A', kind: 'image', src: 'a.png', family: 'plan' })
  assembly = addLayer(assembly, { documentKey: 'b', name: 'B', kind: 'image', src: 'b.png', family: 'plan' })
  assembly = addLayer(assembly, { documentKey: 'c', name: 'C', kind: 'image', src: 'c.png', family: 'plan' })
  const [first, second, third] = assembly.layers
  assembly = {
    ...assembly,
    layers: [
      { ...first, order: 2 },
      { ...second, order: 2 },
      { ...third, order: 1 },
    ],
  }
  const moved = moveLayerOrder(assembly, second.id, 1)
  const displayed = [...moved.layers].sort((left, right) => right.order - left.order)
  assert.equal(displayed[0].id, second.id)
  assert.equal(displayed[1].id, first.id)
  assert.equal(new Set(moved.layers.map((layer) => layer.order)).size, 3)
})

test('une transformation validée bloque la translation et laisse le recadrage libre', () => {
  let assembly = createAssembly()
  assembly = addLayer(assembly, { documentKey: 'pl1', name: 'PL1', kind: 'image', src: 'a.png', family: 'plan' })
  const layerId = assembly.layers[0].id
  assembly = noteContentSize(assembly, layerId, 400, 200)
  assembly = {
    ...assembly,
    layers: assembly.layers.map((layer) => ({ ...layer, spatial: { protege: true, statut: 'reference' } })),
  }
  const before = layerMatrix(assembly.layers[0].transform)
  const blocked = translateLayers(assembly, [layerId], 10, 20)
  sameMatrix(layerMatrix(blocked.layers[0].transform), before)
  const cropped = setLayerCrop(blocked, layerId, { x: 1, y: 2, width: 10, height: 12 })
  assert.equal(cropped.layers[0].crop.width, 10)
  sameMatrix(layerMatrix(cropped.layers[0].transform), before)
  const opened = translateLayers({ ...assembly, spatialEditIds: [layerId] }, [layerId], 10, 20)
  close(opened.layers[0].transform.tx, assembly.layers[0].transform.tx + 10)
})

test('la décomposition retrouve la translation après changement de centre', () => {
  const transform = { tx: 12, ty: 4, rotation: 30, scale: 1.4, cx: 10, cy: 20 }
  const matrix = similarityMatrix(transform)
  const moved = decomposeSimilarity(matrix, { cx: 80, cy: 15 })
  sameMatrix(similarityMatrix(moved), matrix)
})
