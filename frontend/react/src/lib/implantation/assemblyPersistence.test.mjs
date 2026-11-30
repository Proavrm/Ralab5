import assert from 'node:assert/strict'
import test from 'node:test'
import { addCalage, addLayer, createAssembly, noteContentSize, updateLayerTransform } from './assemblyModel.js'
import { AUTOSAVE_DELAY_MS, assemblyDocument, assemblyFromDocument, failureEvent, shouldAutosave, statusText } from './assemblyPersistence.js'

test('le délai automatique est de huit secondes et ignore la vue', () => {
  assert.equal(AUTOSAVE_DELAY_MS, 8000)
  assert.equal(shouldAutosave({ id: 1, status: 'saved' }, false), false)
  assert.equal(shouldAutosave({ id: null, status: 'unsaved' }, true), false)
  assert.equal(shouldAutosave({ id: 1, status: 'saving' }, true), false)
  assert.equal(shouldAutosave({ id: 1, status: 'conflict' }, true), false)
  assert.equal(shouldAutosave({ id: 1, status: 'expired' }, true), false)
  assert.equal(shouldAutosave({ id: 1, status: 'saved' }, true), true)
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
