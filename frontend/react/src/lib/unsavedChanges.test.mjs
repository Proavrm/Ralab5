import assert from 'node:assert/strict'
import test from 'node:test'
import { leaveDecision, registerUnsaved, unsavedState } from './unsavedChanges.js'

test('rien n est demandé quand les données sont enregistrées', () => {
  registerUnsaved('page', { dirty: false, save() {} })
  assert.equal(unsavedState().dirty, false)
  assert.equal(leaveDecision('quit', unsavedState()), 'stay')
})

test('quitter sans enregistrer n enregistre pas', () => {
  registerUnsaved('page', { dirty: true })
  assert.equal(unsavedState().canSave, false)
  assert.equal(leaveDecision('quit'), 'quit')
  assert.equal(leaveDecision('save'), 'stay')
  assert.equal(leaveDecision('cancel'), 'stay')
  registerUnsaved('page', { dirty: false })
})

test('enregistrer et quitter n existe que si un enregistrement non définitif est possible', () => {
  registerUnsaved('fiche', { dirty: true, save() {} })
  assert.equal(unsavedState().canSave, true)
  assert.equal(leaveDecision('save'), 'save')
  registerUnsaved('fiche', { dirty: false })
})
