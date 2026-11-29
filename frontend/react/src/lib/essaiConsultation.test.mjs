import assert from 'node:assert/strict'
import {
  isEssaiActive,
  isEssaiClosedForConsultation,
  isEssaiInProgress,
  isEssaiToLaunch,
  isEssaiToReview,
  isEssaiToValidate,
} from './essaiConsultation.js'
import { describeEssaiDelay } from './essaiSchedule.js'

assert.equal(isEssaiActive('Planifiée'), true)
assert.equal(isEssaiActive('Planifié'), true)
assert.equal(isEssaiActive('Programmé'), true)
assert.equal(isEssaiActive('Programmée'), true)
assert.equal(isEssaiActive('En cours'), true)
assert.equal(isEssaiActive('Importée'), false)
assert.equal(isEssaiToLaunch('Planifiée'), true)
assert.equal(isEssaiToLaunch('Programmé'), true)
assert.equal(isEssaiToLaunch('Programme'), true)
assert.equal(isEssaiToLaunch('Importé'), false)
assert.equal(isEssaiToLaunch('Terminé'), false)
assert.equal(isEssaiToLaunch('Brouillon'), false)
assert.equal(isEssaiClosedForConsultation({ status: 'Programmé', dateEnd: '2021-10-21' }), false)
assert.equal(isEssaiClosedForConsultation({ status: 'Programme', dateEnd: '' }), false)
assert.equal(isEssaiClosedForConsultation({ status: 'Terminé' }), true)
assert.equal(isEssaiClosedForConsultation({ status: 'Brouillon', dateEnd: '2021-01-01' }), true)
assert.equal(isEssaiInProgress('En cours'), true)
assert.equal(isEssaiInProgress('Programmé'), false)
assert.equal(isEssaiInProgress('Terminé'), false)
assert.equal(isEssaiToValidate('Brouillon', 'À valider'), true)
assert.equal(isEssaiToValidate('Terminé', 'Brouillon'), false)
assert.equal(isEssaiToReview({ status: 'Importé', resultLabel: 'moyenne 0,72' }), false)
assert.equal(isEssaiToReview({ status: 'Terminé', resultLabel: 'valeur' }), false)
assert.equal(isEssaiToReview({ status: 'Brouillon', resultLabel: 'valeur' }), true)
assert.equal(describeEssaiDelay({ status: 'Programmé', date_essai: '2022-01-01' }, () => -100), '')
assert.equal(describeEssaiDelay({ status: 'Programmé', date_prevue: '2022-01-01' }, () => -100), '100 j de retard')
assert.equal(isEssaiToLaunch('Programmé'), true)

console.log('consultation status ok')
