import test from 'node:test'
import assert from 'node:assert/strict'
import { buildValidationInfo, canChooseReportModel, correctionCircuitIsOpen } from './essaiValidation.js'

test('le circuit de correction reste visible seulement pendant la demande en cours', () => {
  const pending = buildValidationInfo({
    status: 'Correction demandée',
    requestedBy: 'Ada',
    comment: 'Revoir le point 3',
  })
  assert.equal(correctionCircuitIsOpen(pending), true)
  const answered = buildValidationInfo({
    status: 'À valider',
    requestedBy: 'Ada',
    technicianReply: 'Point 3 corrigé',
  })
  assert.equal(correctionCircuitIsOpen(answered), false)
  assert.equal(answered.technicianReply, 'Point 3 corrigé')
})

test('le circuit de correction disparaît après validation ou émission sans effacer la demande', () => {
  const issued = buildValidationInfo({
    status: 'Émis',
    requestedBy: 'Ada',
    technicianReply: 'Point 3 corrigé',
    comment: 'Revoir le point 3',
  })
  assert.equal(correctionCircuitIsOpen(issued), false)
  assert.equal(issued.requestedBy, 'Ada')
  assert.equal(issued.technicianReply, 'Point 3 corrigé')
  const validated = buildValidationInfo({ status: 'Validé technique', requestedBy: 'Ada' })
  assert.equal(correctionCircuitIsOpen(validated), false)
})

test('le technicien ne choisit pas le modèle ; le validateur et le rédacteur autorisé le peuvent', () => {
  const technician = { cells: [{ module_code: 'laboratoire', action_code: 'update', allowed: true }] }
  const validator = { cells: [{ module_code: 'laboratoire', action_code: 'validate', allowed: true }] }
  assert.equal(canChooseReportModel(technician, { actorEmail: 'tech@nge.fr', designatedRedacteur: 'red@nge.fr' }), false)
  assert.equal(canChooseReportModel(validator, { actorEmail: 'val@nge.fr' }), true)
  assert.equal(canChooseReportModel(technician, { actorEmail: 'red@nge.fr', designatedRedacteur: 'red@nge.fr' }), true)
})
