import test from 'node:test'
import assert from 'node:assert/strict'
import { pmtPreparationNoticeVisible, presentPmtVolumes } from './reportPresentation.js'

test('un volume commun reste dans l en-tête et ne se répète pas par point', () => {
  const view = presentPmtVolumes([
    { volume: '25000' },
    { volume: '25 000' },
  ], '25000')
  assert.equal(view.showInTable, false)
  assert.equal(view.headerVolume, '25000')
})

test('un point sans volume propre reprend le volume commun', () => {
  const view = presentPmtVolumes([
    { volume: '20000' },
    { volume: '' },
  ], '25000')
  assert.equal(view.showInTable, true)
  assert.equal(view.headerVolume, '')
})

test('des volumes différents vont dans le tableau', () => {
  const view = presentPmtVolumes([
    { volume: '25000' },
    { volume: '20000' },
  ], '25000')
  assert.equal(view.showInTable, true)
  assert.equal(view.headerVolume, '')
})

test('l avertissement de préparation disparaît quand les critères sont évalués ou le rapport émis', () => {
  assert.equal(pmtPreparationNoticeVisible({ prepared: true, conformity: 'non_evaluee', status: 'Brouillon' }), true)
  assert.equal(pmtPreparationNoticeVisible({ prepared: true, conformity: 'conforme', status: 'Brouillon' }), false)
  assert.equal(pmtPreparationNoticeVisible({ prepared: true, conformity: 'non_evaluee', status: 'Émis' }), false)
})
