import assert from 'node:assert/strict'
import test from 'node:test'
import { describeDeposit } from './documentDeposit.js'

test('le message distingue un dépôt, une révision et un document connu', () => {
  const revision = { nom_original: 'fiche.pdf', empreinte_sha256: 'abc' }
  assert.match(describeDeposit({ issue: 'cree', statut: 'recue', revision }), /Document enregistré/)
  assert.match(describeDeposit({ issue: 'revision', statut: 'recue', revision }), /Révision enregistrée/)
  assert.match(describeDeposit({ issue: 'connu', reprise: true, statut: 'recue', revision }), /traitement en attente/)
  assert.match(describeDeposit({ issue: 'connu', reprise: false, statut: 'interpretee', revision }), /déjà connu/)
})

test('le message de dépôt ne transporte pas le contexte appelant', () => {
  const message = describeDeposit({
    issue: 'cree',
    statut: 'recue',
    revision: { nom_original: 'fiche.pdf', empreinte_sha256: 'abc' },
  })
  assert.equal(message.includes('chantier'), false)
  assert.equal(message.includes('couche'), false)
})
