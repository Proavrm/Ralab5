import assert from 'node:assert/strict'
import test from 'node:test'
import { selectPublished } from './publishedSelection.js'

const publications = [
  { representation_id: 2, nom: 'plan teste 1', referentiel_id: 8, revision_id: 11, numero: 5 },
  { representation_id: 2, nom: 'plan teste 1', referentiel_id: 8, revision_id: 14, numero: 6 },
  { representation_id: 4, nom: 'Autre assemblage', referentiel_id: 9, revision_id: 12, numero: 1 },
]

test('sans demande précise, la dernière publication est retenue', () => {
  const choice = selectPublished({ publications })
  assert.equal(choice.representationId, 2)
  assert.equal(choice.revisionId, 14)
  assert.equal(choice.referentielId, 8)
  assert.equal(choice.groups.length, 2)
})

test('une représentation demandée ouvre sa dernière révision', () => {
  const choice = selectPublished({ publications, representationId: 4 })
  assert.equal(choice.representationId, 4)
  assert.equal(choice.revisionId, 12)
  assert.equal(choice.referentielId, 9)
})

test('une révision précise est conservée et le référentiel ne change pas', () => {
  const latest = selectPublished({ publications, representationId: 2 })
  const earlier = selectPublished({ publications, representationId: 2, revisionId: 11 })
  assert.equal(earlier.revisionId, 11)
  assert.equal(earlier.representationId, latest.representationId)
  assert.equal(earlier.referentielId, latest.referentielId)
})

test('une révision inconnue ne remplace pas la dernière publication par un autre fond', () => {
  const choice = selectPublished({ publications, revisionId: 99 })
  assert.equal(choice.revisionId, 14)
  assert.equal(choice.representationId, 2)
})

test('aucune publication ne produit pas de sélection', () => {
  const choice = selectPublished({ publications: [] })
  assert.equal(choice.representationId, null)
  assert.equal(choice.revisionId, null)
})
