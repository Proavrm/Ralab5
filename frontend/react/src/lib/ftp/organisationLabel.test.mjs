import assert from 'node:assert/strict'
import test from 'node:test'
import { matchesOrganisation, organisationLabel } from './organisationLabel.js'

test('le sigle et la raison sociale de SEG restent lisibles ensemble', () => {
  const seg = { sigle: 'SEG', raison_sociale: 'Société des Enrobés du Genevois', nom: 'Société des Enrobés du Genevois' }
  assert.equal(organisationLabel(seg), 'SEG — Société des Enrobés du Genevois')
  assert.equal(matchesOrganisation(seg, 'SEG'), true)
  assert.equal(matchesOrganisation(seg, 'genevois'), true)
  assert.equal(matchesOrganisation(seg, 'SEC'), false)
})

test('SEC suit la même forme et un sigle seul n’est pas doublé', () => {
  assert.equal(
    organisationLabel({ sigle: 'SEC', raison_sociale: 'Société des Enrobés Clermontois', nom: 'Société des Enrobés Clermontois' }),
    'SEC — Société des Enrobés Clermontois',
  )
  assert.equal(organisationLabel({ nom: 'NGE', sigle: '', raison_sociale: '' }), 'NGE')
})
