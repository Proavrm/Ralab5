import assert from 'node:assert/strict'
import test from 'node:test'
import {
  realizationNormHeader,
  realizationNormLabel,
  realizationNormMissing,
} from './normativeReferences.js'

test('une feuille gelée sans norme principale affiche le libellé de configuration', () => {
  const references = { frozen: true, historical: false, normes: [] }
  assert.equal(realizationNormMissing(references), true)
  assert.equal(realizationNormLabel(references), 'Référence normative à configurer')
})

test('une feuille historique sans gel n invente pas de norme', () => {
  const references = { frozen: false, historical: true, normes: [] }
  assert.equal(realizationNormMissing(references), false)
  assert.equal(realizationNormLabel(references), '')
  assert.equal(realizationNormHeader(references), '')
})

test('la norme principale conserve l édition figée', () => {
  const references = {
    frozen: true,
    historical: false,
    normes: [{ role: 'principale', canonical_code: 'NF EN 13036-1', edition_id: 4, edition_label: '2010' }],
  }
  assert.equal(realizationNormLabel(references), 'NF EN 13036-1 — 2010')
  assert.equal(realizationNormHeader(references), '(NF EN 13036-1 — 2010)')
})
