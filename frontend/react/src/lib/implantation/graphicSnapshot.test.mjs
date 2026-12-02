import assert from 'node:assert/strict'
import test from 'node:test'
import {
  applyKnownNativeSizes,
  createResponseGate,
  describeGraphicSnapshot,
  navigationFrameKey,
  rememberNativeSize,
  resourceIdentity,
  shouldApplyNavigationFrame,
  snapshotAssembly,
  spatialActionAllowed,
} from './graphicSnapshot.js'

function layer(patch = {}) {
  return {
    client_key: 'calque-1',
    nom: 'Plan',
    role: 'technique',
    kind: 'image',
    ordre: 1,
    visible: true,
    opacity: 1,
    locked: true,
    source_path: 'Plans/affaire/plan.png',
    document_version: '1',
    page_number: 1,
    source_unavailable: false,
    matrix: { a: 1, b: 0, c: 0, d: 1, e: 0, f: 0 },
    center_x: 0,
    center_y: 0,
    crop: null,
    empreinte_sha256: '',
    largeur_native: null,
    hauteur_native: null,
    ...patch,
  }
}

function document(revisionId, layerPatch = {}, documentPatch = {}) {
  return {
    nom: `Publication ${revisionId}`,
    referentiel_libelle: 'Référentiel',
    revision_id: revisionId,
    layers: [layer(layerPatch)],
    groups: [],
    calages: [],
    calibration: null,
    ...documentPatch,
  }
}

test('deux publications du même fichier conservent chacune sa géométrie', () => {
  const shared = { source_path: 'Plans/affaire/plan.png', empreinte_sha256: '' }
  let catalog = rememberNativeSize({}, resourceIdentity(layer(shared)), 1200, 800)
  catalog = rememberNativeSize(catalog, resourceIdentity(layer(shared)), 1200, 800)
  const fourth = snapshotAssembly(document(4, {
    ...shared,
    matrix: { a: 1, b: 0, c: 0, d: 1, e: 10, f: 4 },
    crop: null,
  }), catalog, 'general')
  const sixth = snapshotAssembly(document(6, {
    ...shared,
    matrix: { a: 1, b: 0, c: 0, d: 1, e: 80, f: 25 },
    crop: { x: 40, y: 20, width: 300, height: 180 },
  }), catalog, 'revision')
  assert.equal(sixth.layers[0].contentWidth, 1200)
  assert.equal(sixth.layers[0].contentHeight, 800)
  assert.equal(sixth.layers[0].crop.width, 300)
  assert.ok(Math.abs(sixth.layers[0].transform.tx - 80) < 1e-6)
  assert.ok(Math.abs(fourth.layers[0].transform.tx - 10) < 1e-6)
  assert.equal(fourth.layers[0].crop, null)
  assert.equal(sixth.snapshotRevisionId, 6)
  assert.notEqual(navigationFrameKey('revision', 6, sixth), navigationFrameKey('general', 4, fourth))
})

test('une dimension déjà persistée n’est pas remplacée par le catalogue', () => {
  const catalog = rememberNativeSize({}, resourceIdentity(layer()), 100, 50)
  const hydrated = applyKnownNativeSizes(document(6, {
    largeur_native: 640,
    hauteur_native: 480,
    matrix: { a: 1, b: 0, c: 0, d: 1, e: 7, f: 9 },
  }), catalog)
  assert.equal(hydrated.layers[0].largeur_native, 640)
  assert.equal(hydrated.layers[0].hauteur_native, 480)
  assert.equal(hydrated.layers[0].matrix.e, 7)
})

test('une empreinte différente n’emprunte pas les dimensions d’une autre ressource', () => {
  const catalog = rememberNativeSize({}, 'sha256:aaa', 100, 50)
  const hydrated = applyKnownNativeSizes(document(6, {
    empreinte_sha256: 'bbb',
    source_path: 'Plans/affaire/plan.png',
  }), catalog)
  assert.equal(hydrated.layers[0].largeur_native, null)
})

test('les réponses asynchrones hors ordre ne remplacent pas la révision demandée', () => {
  const gate = createResponseGate()
  const askedSixth = gate.issue({ mode: 'revision', revisionId: 6 })
  const askedFourth = gate.issue({ mode: 'revision', revisionId: 4 })
  assert.equal(gate.accept(askedSixth, 6), false)
  assert.equal(gate.accept(askedFourth, 6), false)
  assert.equal(gate.accept(askedFourth, 4), true)
  const askedGeneral = gate.issue({ mode: 'general', revisionId: 4 })
  assert.equal(gate.accept(askedFourth, 4), false)
  assert.equal(gate.accept(askedGeneral, 4), true)
  const askedSixthAgain = gate.issue({ mode: 'revision', revisionId: 6 })
  assert.equal(gate.accept(askedGeneral, 4), false)
  assert.equal(gate.accept(askedSixthAgain, 4), false)
  assert.equal(gate.accept(askedSixthAgain, 6), true)
})

test('le fond n’est prêt que lorsque la révision chargée a ses dimensions', () => {
  const pending = describeGraphicSnapshot({
    mode: 'revision',
    requestedRevisionId: 6,
    document: null,
    assembly: null,
  })
  assert.equal(pending.requestedRevisionId, 6)
  assert.equal(pending.loadingRevisionId, 6)
  assert.equal(pending.loadedRevisionId, null)
  assert.equal(pending.availability, 'loading')
  assert.equal(spatialActionAllowed(pending), false)

  const catalog = rememberNativeSize({}, resourceIdentity(layer()), 400, 200)
  const assembly = snapshotAssembly(document(6), catalog, 'revision')
  const ready = describeGraphicSnapshot({
    mode: 'revision',
    requestedRevisionId: 6,
    document: document(6),
    assembly,
  })
  assert.equal(ready.loadedRevisionId, 6)
  assert.equal(ready.loadingRevisionId, null)
  assert.equal(ready.availability, 'ready')
  assert.equal(spatialActionAllowed(ready), true)

  const waitingResource = describeGraphicSnapshot({
    mode: 'revision',
    requestedRevisionId: 6,
    document: document(6),
    assembly,
    resourcesPending: true,
  })
  assert.equal(waitingResource.loadedRevisionId, 6)
  assert.equal(waitingResource.availability, 'loading')
  assert.equal(spatialActionAllowed(waitingResource), false)

  const wrongMode = describeGraphicSnapshot({
    mode: 'revision',
    requestedRevisionId: 6,
    document: document(6),
    assembly: { ...assembly, snapshotMode: 'general' },
  })
  assert.equal(wrongMode.availability, 'loading')
  assert.equal(spatialActionAllowed(wrongMode), false)
})

test('le cadrage de navigation ne se relance pas sans changement de contenu', () => {
  const catalog = rememberNativeSize({}, resourceIdentity(layer()), 400, 200)
  const assembly = snapshotAssembly(document(6, {
    matrix: { a: 1, b: 0, c: 0, d: 1, e: 12, f: 4 },
    crop: { x: 10, y: 10, width: 100, height: 80 },
  }), catalog, 'revision')
  const key = navigationFrameKey('revision', 6, assembly)
  assert.match(key, /^navigation:revision:6:/)
  assert.equal(shouldApplyNavigationFrame(key, key), false)
  assert.equal(shouldApplyNavigationFrame('', key), true)
  assert.equal(shouldApplyNavigationFrame(key, ''), false)
})
