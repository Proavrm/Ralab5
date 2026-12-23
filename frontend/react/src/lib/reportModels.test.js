import test from 'node:test'
import assert from 'node:assert/strict'
import { resolveReportModel, storedPresentationModel } from './reportModels.js'

test('une révision figée conserve Concept 03', () => {
  assert.equal(resolveReportModel({ locked: true, stored: 'concept03', requested: 'actuel' }), 'concept03')
  assert.equal(resolveReportModel({ locked: true, stored: '', requested: 'concept03' }), 'actuel')
})

test('une révision figée conserve Concept 04 sans le substituer', () => {
  assert.equal(resolveReportModel({ locked: true, stored: 'concept04', requested: 'actuel' }), 'concept04')
  assert.equal(resolveReportModel({ locked: true, stored: 'concept03', requested: 'concept04' }), 'concept03')
})

test('la copie de travail prime sur le choix local', () => {
  assert.equal(resolveReportModel({ working: 'concept03', requested: 'actuel' }), 'concept03')
  assert.equal(resolveReportModel({ working: '', requested: 'concept03' }), 'concept03')
})

test('le modèle figé est lu dans la révision et pas seulement dans l adresse', () => {
  const revision = {
    context: {},
    report: {},
    payload: { context: { presentation_model: 'concept03' }, payload: { points_rows: [] } },
  }
  assert.equal(storedPresentationModel(revision), 'concept03')
  assert.equal(resolveReportModel({ locked: true, stored: storedPresentationModel(revision), requested: 'actuel' }), 'concept03')
})
