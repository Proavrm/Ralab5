import assert from 'node:assert/strict'
import {
  isUnsavedFeuilleUid,
  officialTerrainFeuilleReference,
  terrainSavePlan,
} from './terrainFeuilleIdentity.js'

assert.equal(isUnsavedFeuilleUid(''), true)
assert.equal(isUnsavedFeuilleUid('new'), true)
assert.equal(isUnsavedFeuilleUid('42'), false)

assert.equal(terrainSavePlan({ uid: '', interventionId: '' }), 'refuse')
assert.equal(terrainSavePlan({ uid: 'new', interventionId: '15' }), 'create')
assert.equal(terrainSavePlan({ uid: '42', interventionId: '' }), 'update')

assert.equal(officialTerrainFeuilleReference({ reference: '2026-SP-PMT0007' }), '2026-SP-PMT0007')
assert.equal(
  officialTerrainFeuilleReference({ meta: { chrono: 'ancien' }, subject_row: { reference: '2026-SP-PMT0003' } }),
  '2026-SP-PMT0003',
)
assert.equal(officialTerrainFeuilleReference({ meta: { chrono: 'ancien' } }), '')

console.log('terrain feuille save rules ok')
