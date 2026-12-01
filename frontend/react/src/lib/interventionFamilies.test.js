import test from 'node:test'
import assert from 'node:assert/strict'
import {
  suggestInterventionFamily,
  familyForStoredType,
  campaignInterventionDefaults,
  selectableInterventionTypes,
} from './interventionFamilies.js'

test('une campagne d’enrobés propose le suivi, pas son libellé comme type', () => {
  assert.equal(suggestInterventionFamily({ campaign: { code: 'ENR', label: 'Suivi d’enrobés' } }), 'Suivi et assistance technique')
  assert.equal(campaignInterventionDefaults({ code: 'DE' }).finalite, 'Contrôle de matériaux')
  assert.equal(campaignInterventionDefaults({ code: 'DE' }).type_intervention, undefined)
})

test('une campagne de plateforme propose les essais terrain', () => {
  assert.equal(suggestInterventionFamily({ campaign: { code: 'PLD' } }), 'Essais et contrôles terrain')
})

test('une reconnaissance propose sa famille', () => {
  assert.equal(suggestInterventionFamily({ campaign: { code: 'SO', label: 'Reconnaissance géotechnique' } }), 'Reconnaissances géotechniques')
})

test('un libellé historique reste lisible et n’est pas réécrit', () => {
  const options = selectableInterventionTypes('Coupes de sondages')
  assert.equal(options[0], 'Coupes de sondages')
  assert.equal(familyForStoredType('Coupes de sondages'), 'Reconnaissances géotechniques')
  assert.equal(familyForStoredType('Note technique'), '')
  assert.equal(familyForStoredType('Visite de constat'), 'Visites et constats')
})
