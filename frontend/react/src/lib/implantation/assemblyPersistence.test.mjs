import assert from 'node:assert/strict'
import test from 'node:test'
import { addCalageMark, applyCalagePreview, calculateCalage, cancelCalagePreview, configureCalage } from './assemblyCalage.js'
import { addCalage, addLayer, assemblyBounds, createAssembly, createEditHistory, isStableMatrix, layerMatrix, noteContentSize, pushEdit, redoEdit, setLayerCrop, undoEdit, updateLayerTransform } from './assemblyModel.js'
import { AUTOSAVE_DELAY_MS, assemblyDocument, assemblyFromDocument, failureEvent, shouldAutosave, statusText } from './assemblyPersistence.js'

test('le délai automatique est de huit secondes et ignore la vue', () => {
  assert.equal(AUTOSAVE_DELAY_MS, 8000)
  assert.equal(shouldAutosave({ id: 1, status: 'saved' }, false), false)
  assert.equal(shouldAutosave({ id: null, status: 'unsaved' }, true), false)
  assert.equal(shouldAutosave({ id: 1, status: 'saving' }, true), false)
  assert.equal(shouldAutosave({ id: 1, status: 'conflict' }, true), false)
  assert.equal(shouldAutosave({ id: 1, status: 'expired' }, true), false)
  assert.equal(shouldAutosave({ id: 1, status: 'saved' }, true), true)
  assert.equal(shouldAutosave({ id: 1, status: 'error' }, true, { signature: 'a', rejectedSignature: 'a' }), false)
  assert.equal(shouldAutosave({ id: 1, status: 'error' }, true, { signature: 'b', rejectedSignature: 'a' }), true)
})

test('les états restent distincts et confirmés par le serveur', () => {
  assert.equal(statusText({ id: null, status: 'unsaved' }, true), 'Non enregistré')
  assert.equal(statusText({ id: 4, status: 'saved', savedAt: '2026-11-30T10:00:00' }, true), 'Modifications non enregistrées')
  assert.equal(statusText({ id: 4, status: 'saving' }, false), 'Enregistrement en cours')
  assert.match(statusText({ id: 4, status: 'saved', savedAt: '2026-11-30T10:00:00' }, false), /^Enregistré/)
  assert.equal(statusText({ id: 4, status: 'error', error: 'Erreur réseau.' }, true), 'Erreur réseau.')
  assert.equal(statusText({ id: 4, status: 'conflict' }, true), 'Conflit de modification')
  assert.equal(statusText({ id: 4, status: 'expired' }, true), 'Session expirée')
  assert.equal(failureEvent(409).type, 'conflict')
  assert.equal(failureEvent(401).type, 'expired')
  assert.equal(failureEvent(0).type, 'error')
})

test('quatre plans, plusieurs calages, matrices, groupes et calibration survivent sans aperçu', () => {
  let assembly = createAssembly()
  for (const name of ['PL1.png', 'PL2.png', 'PL3.png', 'PL4.png']) {
    assembly = addLayer(assembly, { documentKey: name, name, kind: 'image', src: `Plans/2026-RA-023/${name}`, sourcePath: `Plans/2026-RA-023/${name}`, family: 'plan' })
    assembly = noteContentSize(assembly, assembly.layers.at(-1).id, 400, 200)
  }
  assembly = updateLayerTransform(assembly, assembly.layers[1].id, { tx: 30, rotation: 10, scale: 0.5 })
  assembly.layers[0].crop = { x: 5, y: 6, width: 40, height: 20 }
  assembly.groups = [{ id: 'groupe-1', name: 'EXE', visible: false, locked: true, transform: assembly.layers[0].transform }]
  assembly.layers[3].groupId = 'groupe-1'
  assembly = addCalage(assembly)
  assembly.calages[1] = { ...assembly.calages[1], referenceLayerId: assembly.layers[1].id, mobileId: assembly.layers[2].id }
  assembly.calage = { ...assembly.calage, preview: { kind: 'layer', id: 'temporaire', matrix: { a: 9 } } }
  assembly.calibration = { ax: 0, ay: 0, bx: 100, by: 0, graphicDistance: 100, realDistance: 25, factor: 0.25, origin: 'locale', directionalCaution: false, reliable: true, check: null }
  const document = assemblyDocument(assembly)
  assert.equal(document.layers.length, 4)
  assert.equal(document.calages.length, 2)
  assert.equal(document.calages.some((item) => item.preview), false)
  assert.equal(document.calibration.factor, 0.25)
  assert.equal(document.layers[0].crop.width, 40)
  const restored = assemblyFromDocument({
    ...document,
    nom: 'Assemblage',
    referentiel_libelle: 'Référentiel de travail',
    layers: document.layers.map((layer) => ({ ...layer, source_unavailable: layer.client_key.endsWith('4') })),
  })
  assert.equal(restored.layers.length, 4)
  assert.equal(restored.layers[3].sourceUnavailable, true)
  assert.ok(Math.abs(restored.layers[1].transform.tx - 30) < 1e-6)
  assert.equal(restored.groups[0].locked, true)
  assert.equal(restored.calibration.factor, 0.25)
  assert.equal(restored.calage.preview, null)
})

test('enregistrer et rouvrir un recadrage conserve la matrice et les limites visibles', () => {
  let assembly = createAssembly()
  assembly = addLayer(assembly, { documentKey: 'PL1.png', name: 'PL1.png', kind: 'image', src: 'Plans/PL1.png', sourcePath: 'Plans/PL1.png', family: 'plan' })
  assembly = noteContentSize(assembly, assembly.layers[0].id, 400, 200)
  assembly = updateLayerTransform(assembly, assembly.layers[0].id, { tx: 12, ty: 4, rotation: 25, scale: 1.2 })
  const matrix = layerMatrix(assembly.layers[0].transform)
  assembly = setLayerCrop(assembly, assembly.layers[0].id, { x: 40, y: 20, width: 120, height: 70 })
  const document = assemblyDocument(assembly)
  for (const key of ['a', 'b', 'c', 'd', 'e', 'f']) {
    assert.ok(Math.abs(document.layers[0].matrix[key] - matrix[key]) < 1e-6)
  }
  assert.equal(document.layers[0].crop.width, 120)
  let restored = assemblyFromDocument(document)
  restored = noteContentSize(restored, restored.layers[0].id, 400, 200)
  const reopened = layerMatrix(restored.layers[0].transform)
  for (const key of ['a', 'b', 'c', 'd', 'e', 'f']) {
    assert.ok(Math.abs(matrix[key] - reopened[key]) < 1e-6)
  }
  assert.equal(restored.layers[0].crop.x, 40)
  const bounds = assemblyBounds(restored)
  assert.ok(bounds.maxX - bounds.minX < 400)
  assert.ok(bounds.maxY - bounds.minY < 200)
})

test('rouvrir un assemblage puis ajouter un repère ne réutilise pas un identifiant', () => {
  let assembly = createAssembly()
  assembly = addLayer(assembly, { documentKey: 'PL1.png', name: 'PL1.png', kind: 'image', src: 'Plans/PL1.png', sourcePath: 'Plans/PL1.png', family: 'plan' })
  assembly = noteContentSize(assembly, assembly.layers[0].id, 400, 200)
  assembly = configureCalage(assembly, { mobileKind: 'layer', mobileId: assembly.layers[0].id, method: 'similitude', referenceLayerId: assembly.layers[0].id })
  assembly = addCalageMark(assembly, { sourceLayerId: assembly.layers[0].id, sourceX: 0, sourceY: 0, targetX: 10, targetY: 0, role: 'calcul', targetOrigin: 'saisie' })
  assembly = addCalageMark(assembly, { sourceLayerId: assembly.layers[0].id, sourceX: 20, sourceY: 0, targetX: 40, targetY: 0, role: 'controle', targetOrigin: 'saisie' })
  const restored = assemblyFromDocument(assemblyDocument(assembly))
  const extended = addCalageMark(restored, { sourceLayerId: restored.layers[0].id, sourceX: 5, sourceY: 5, targetX: 15, targetY: 5, role: 'calcul', targetOrigin: 'saisie' })
  const keys = assemblyDocument(extended).calages.flatMap((calage) => calage.marks.map((mark) => mark.client_key))
  assert.equal(new Set(keys).size, keys.length)
  assert.equal(keys.length, 3)
})

test('calculer, annuler, appliquer, défaire et rouvrir conserve la matrice et les repères', () => {
  let assembly = createAssembly()
  assembly = addLayer(assembly, { documentKey: 'PL1.png', name: 'PL1.png', kind: 'image', src: 'Plans/PL1.png', sourcePath: 'Plans/PL1.png', family: 'plan' })
  assembly = noteContentSize(assembly, assembly.layers[0].id, 400, 200)
  assembly = configureCalage(assembly, { mobileKind: 'layer', mobileId: assembly.layers[0].id, method: 'similitude', referenceLayerId: assembly.layers[0].id })
  assembly = addCalageMark(assembly, { sourceLayerId: assembly.layers[0].id, sourceX: 0, sourceY: 0, targetX: 8, targetY: 0, role: 'calcul', targetOrigin: 'saisie' })
  assembly = addCalageMark(assembly, { sourceLayerId: assembly.layers[0].id, sourceX: 10, sourceY: 0, targetX: 28, targetY: 0, role: 'calcul', targetOrigin: 'saisie' })
  let history = createEditHistory(assembly)
  const first = calculateCalage(assembly)
  assert.equal(first.error, null)
  const cancelled = cancelCalagePreview(first.assembly)
  assert.equal(cancelled.calage.preview, null)
  const second = calculateCalage(cancelled)
  const applied = applyCalagePreview(second.assembly)
  history = pushEdit(history, second.assembly, applied)
  const undone = undoEdit(history, applied)
  const redone = redoEdit(undone.history, undone.assembly)
  const matrix = layerMatrix(redone.assembly.layers[0].transform)
  assert.equal(isStableMatrix(matrix), true)
  const document = assemblyDocument(redone.assembly)
  assert.equal(document.calages.some((item) => item.preview), false)
  const restored = assemblyFromDocument(document)
  const reopened = layerMatrix(restored.layers[0].transform)
  for (const key of ['a', 'b', 'c', 'd', 'e', 'f']) {
    assert.ok(Math.abs(matrix[key] - reopened[key]) < 1e-6)
  }
  assert.deepEqual(
    restored.calage.marks.map((mark) => mark.role),
    redone.assembly.calage.marks.map((mark) => mark.role),
  )
})
