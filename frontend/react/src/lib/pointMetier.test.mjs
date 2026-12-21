import assert from 'node:assert/strict'
import test from 'node:test'
import { businessPointLabel, permanentPointNumber, planPointLabel, sheetPointLabel, shortInterventionReference } from './pointMetier.js'
import { presentPmtReport } from './pmt/reportPresentation.js'

test('le libellé complet se calcule sans réécrire le numéro enregistré', () => {
  assert.equal(shortInterventionReference('2026-SP-INT0027'), 'INT0027')
  assert.equal(permanentPointNumber('P1'), 1)
  assert.equal(permanentPointNumber('25'), 25)
  assert.equal(permanentPointNumber('S1'), null)
  assert.equal(businessPointLabel({
    method: 'PMT',
    interventionReference: '2026-SP-INT0027',
    point: 'P1',
  }), 'PMT-INT0027-P01')
  assert.equal(businessPointLabel({
    method: 'PMT',
    interventionReference: '2026-SP-INT0027',
    point: 'P25',
  }), 'PMT-INT0027-P25')
  assert.equal(businessPointLabel({
    method: 'SC',
    interventionReference: '2026-SP-INT0028',
    point: '1',
  }), 'SC-INT0028-P01')
  assert.equal(businessPointLabel({
    method: 'PMT',
    interventionReference: '2026-SP-INT0027',
    point: 'S1',
  }), 'S1')
})

test('le rapport PMT affiche le numéro permanent P36 et conserve l’identifiant métier', () => {
  const named = presentPmtReport(
    { points_rows: [{ point: 'PMT-INT0027-P36', profondeur_macrotexture_mm: 0.7 }] },
    { intervention_reference: '2026-SP-INT0027' },
  )
  assert.equal(named.rows[0].point, 'P36')
  assert.equal(sheetPointLabel('PMT-INT0027-P36'), 'P36')
  assert.equal(planPointLabel('P36'), 'PMT-P36')
  const plain = presentPmtReport(
    { points_rows: [{ point: 1, profondeur_macrotexture_mm: 0.7 }] },
    {},
  )
  assert.equal(plain.rows[0].point, 'P1')
})
