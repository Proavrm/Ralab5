import assert from 'node:assert/strict'
import test from 'node:test'
import { clearRecovery, readRecovery, recoveryIsNewer, writeRecovery } from './workRecovery.js'

function memory() {
  const values = new Map()
  return {
    getItem: (key) => (values.has(key) ? values.get(key) : null),
    setItem: (key, value) => values.set(key, value),
    removeItem: (key) => values.delete(key),
  }
}

test('la reprise reste isolée par utilisateur et par révision', () => {
  const storage = memory()
  writeRecovery(storage, { user: 'Marco@nge.fr', revisionId: 10, scope: 'extraction', payload: { raw: 'travail' } })
  assert.equal(readRecovery(storage, { user: 'autre@nge.fr', revisionId: 10, scope: 'extraction' }), null)
  assert.equal(readRecovery(storage, { user: 'marco@nge.fr', revisionId: 11, scope: 'extraction' }), null)
  const own = readRecovery(storage, { user: 'marco@nge.fr', revisionId: 10, scope: 'extraction' })
  assert.equal(own.payload.raw, 'travail')
  assert.equal(own.kind, 'reprise')
  clearRecovery(storage, { user: 'marco@nge.fr', revisionId: 10, scope: 'extraction' })
  assert.equal(readRecovery(storage, { user: 'marco@nge.fr', revisionId: 10, scope: 'extraction' }), null)
})

test('une reprise plus ancienne ne remplace pas un enregistrement plus récent', () => {
  const older = { enregistre_le: '2026-12-08T10:00:00.000Z' }
  const newer = { enregistre_le: '2026-12-09T10:00:00.000Z' }
  assert.equal(recoveryIsNewer(older, '2026-12-09T08:00:00.000Z'), false)
  assert.equal(recoveryIsNewer(newer, '2026-12-09T08:00:00.000Z'), true)
  assert.equal(recoveryIsNewer(newer, ''), true)
})
