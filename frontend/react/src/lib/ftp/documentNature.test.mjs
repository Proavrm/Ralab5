import assert from 'node:assert/strict'
import test from 'node:test'
import { depositFields, depositKind, depositOpening, kindFromContext, routeAfterDeposit } from './documentNature.js'

test('le dépôt FTP ouvre le parcours d’extraction', () => {
  assert.equal(routeAfterDeposit('ftp'), 'ftp')
  assert.equal(depositKind('ftp').lienNature, 'technique')
  assert.equal(depositFields('ftp').usage, undefined)
})

test('le dépôt catalogue n’ouvre pas l’extraction FTP', () => {
  assert.equal(routeAfterDeposit('catalogue'), 'catalogue')
  assert.equal(depositFields('catalogue').usage, 'justificatif')
  assert.equal(depositKind('catalogue').lienNature, 'catalogue_production')
})

test('complémentaire et autre restent en stockage sans extraction', () => {
  assert.equal(routeAfterDeposit('complementaire'), 'store')
  assert.equal(routeAfterDeposit('autre'), 'store')
  assert.equal(depositFields('autre').usage, 'justificatif')
})

test('ajouter un document laisse choisir la nature', () => {
  assert.equal(kindFromContext({ referenceId: '12', catalogueId: '3' }), '')
  assert.equal(kindFromContext({ action: 'deposer', catalogue: '3', reference: '9' }), '')
  assert.equal(kindFromContext({ kind: 'ftp', referenceId: '12' }), 'ftp')
  assert.equal(kindFromContext({ action: 'reprendre', referenceId: '12' }), 'ftp')
})

test('un import de catalogue contextualisé préremplit la nature', () => {
  assert.equal(kindFromContext({ catalogueImport: true }), 'catalogue')
  assert.equal(kindFromContext({ catalogueId: '7' }), 'catalogue')
  assert.equal(kindFromContext({}), '')
})

test('un contexte absent ne bloque pas l ouverture du dépôt', () => {
  assert.equal(kindFromContext(null), '')
  assert.equal(kindFromContext(undefined), '')
  const opened = depositOpening({ context: null, lockedKind: '' })
  assert.equal(opened.kind, 'ftp')
  assert.equal(opened.locked, false)
})

test('les quatre dépôts s ouvrent sans exiger une entité préalable', () => {
  const independent = depositOpening({ context: null, lockedKind: '' })
  const fromProduct = depositOpening({
    context: { catalogueId: '2', referenceId: '15', produitId: '4', action: 'deposer', code: '160' },
    lockedKind: '',
  })
  const fromReference = depositOpening({
    context: { catalogueId: '2', referenceId: '15', action: 'deposer', code: '160' },
    lockedKind: '',
  })
  const originalFtp = depositOpening({
    context: { catalogueId: '2', referenceId: '15', kind: 'ftp', action: 'deposer' },
    lockedKind: 'ftp',
  })
  const revision = depositOpening({ context: null, lockedKind: '', defaultKind: '' })
  for (const opened of [independent, fromProduct, fromReference, revision]) {
    assert.equal(opened.locked, false)
    assert.equal(opened.kind, 'ftp')
  }
  assert.equal(originalFtp.kind, 'ftp')
  assert.equal(originalFtp.locked, true)
  assert.equal(depositOpening({ context: null, lockedKind: 'ftp' }).locked, true)
})
