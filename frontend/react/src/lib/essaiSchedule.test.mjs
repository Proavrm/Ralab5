import assert from 'node:assert/strict'
import { describeEssaiDelay, essaiStillToRealize } from './essaiSchedule.js'

const past = () => -400
const future = () => 3

assert.equal(describeEssaiDelay({ status: 'Programmé', dateStart: '2022-07-13' }, past), '')
assert.equal(describeEssaiDelay({ status: 'Importé', date_prevue: '2022-07-13' }, past), '')
assert.equal(describeEssaiDelay({ status: 'Programmé', date_essai: '2024-03-07' }, past), '')
assert.equal(describeEssaiDelay({ status: 'Planifiée' }, past), '')
assert.equal(describeEssaiDelay({ status: 'Programmé', date_prevue: '2026-11-20', mesures_count: 32 }, past), '400 j de retard')
assert.equal(describeEssaiDelay({ status: 'En cours', echeance: '2026-12-01' }, future), '')
assert.equal(essaiStillToRealize('Terminé'), false)
assert.equal(essaiStillToRealize('Planifiée'), true)

console.log('essai schedule ok')
