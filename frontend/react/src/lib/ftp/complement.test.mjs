import assert from 'node:assert/strict'
import test from 'node:test'
import { missingPrompts, siteSuggestion } from './complement.js'

test('une information déjà extraite n’est pas redemandée et le laboratoire ne vient pas de la centrale', () => {
  const prompts = missingPrompts('bitumineux', {
    fabricants: [{ valeur: 'NGE', provenance: 'extraite' }],
    fournisseurs: [],
    sites: [],
    laboratoires: [{ valeur: 'LC2', provenance: 'extraite' }],
    formulation: { valeur: 'BB 0/10', provenance: 'extraite' },
    designation_commerciale: null,
    code_production: null,
    reference_catalogue: null,
  })
  assert.equal(prompts.some((item) => item.key === 'fabricants'), false)
  assert.equal(prompts.some((item) => item.key === 'laboratoires'), false)
  assert.equal(prompts.some((item) => item.key === 'formulation'), false)
  assert.equal(prompts.some((item) => item.label === "Centrale d'enrobage"), true)
  assert.equal(siteSuggestion('granulats').label, "Carrière ou usine d'origine")
  assert.equal(siteSuggestion('metaux').label, 'Site de production')
})
