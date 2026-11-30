import test from 'node:test'
import assert from 'node:assert/strict'
import { combineOperatorEntries, identitiesFromEntries, operatorIdentities } from './equipmentSelection.js'

test('un nom historique n est pas converti en compte', () => {
  const entries = combineOperatorEntries(['Sylvain LHOPITAL'], [])
  assert.equal(entries[0].source, 'historique')
  assert.equal(entries[0].email, '')
  const kept = operatorIdentities(['Sylvain LHOPITAL'], [{ display_name: 'Sylvain LHOPITAL', email: 'sylvain@nge.fr' }], [])
  assert.equal(kept[0].email, '')
})

test('deux homonymes officiels restent distincts', () => {
  const entries = combineOperatorEntries(['Marie Martin', 'Marie Martin'], [
    { display_name: 'Marie Martin', email: 'marie.sp@nge.fr', source: 'officiel' },
    { display_name: 'Marie Martin', email: 'marie.lc@nge.fr', source: 'officiel' },
  ])
  assert.deepEqual(entries.map((item) => item.email), ['marie.sp@nge.fr', 'marie.lc@nge.fr'])
})

test('un intervenant externe n a pas d adresse', () => {
  const stored = identitiesFromEntries([{ label: 'Entreprise X', email: 'faux@nge.fr', source: 'externe' }])
  assert.equal(stored[0].email, '')
  assert.equal(stored[0].source, 'externe')
})
