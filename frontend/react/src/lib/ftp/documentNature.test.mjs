import assert from 'node:assert/strict'
import test from 'node:test'
import { depositFields, depositKind, kindFromContext, routeAfterDeposit } from './documentNature.js'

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
