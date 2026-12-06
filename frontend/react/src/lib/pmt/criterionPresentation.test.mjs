import assert from 'node:assert/strict'
import test from 'node:test'
import { meanCriterionDetail } from './criterionPresentation.js'

test('the mean criterion shows the mean, the threshold and the source, without a percentage', () => {
  const text = meanCriterionDetail(
    { actif: true, pmt_moyenne_min_mm: '0.6', source: 'NORME', reference: '' },
    { etat: 'conforme', seuil: 0.6, proportion: 0 },
    0.72,
  )
  assert.equal(text, 'Conforme - moyenne 0,72 mm - seuil 0,60 mm - NORME')
  assert.equal(text.includes('%'), false)
})
