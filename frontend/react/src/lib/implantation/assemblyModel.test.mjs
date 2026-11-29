import assert from 'node:assert/strict'
import test from 'node:test'
import {
  addLayer,
  addLayersToGroup,
  assemblyBounds,
  createAssembly,
  createGroup,
  decomposeSimilarity,
  dissolveGroup,
  inverseMatrix,
  multiplyMatrix,
  noteContentSize,
  removeLayersFromGroup,
  similarityMatrix,
  transformPoint,
  translateGroups,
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

test('la décomposition retrouve la translation après changement de centre', () => {
  const transform = { tx: 12, ty: 4, rotation: 30, scale: 1.4, cx: 10, cy: 20 }
  const matrix = similarityMatrix(transform)
  const moved = decomposeSimilarity(matrix, { cx: 80, cy: 15 })
  sameMatrix(similarityMatrix(moved), matrix)
})
