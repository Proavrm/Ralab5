import assert from 'node:assert/strict'
import test from 'node:test'
import { plContractCriteria, plEquipmentPatch, plEquipmentValue, plSignedRealisation } from './plSheetAlignment.js'

test('les critères transmis restent distincts et vides quand ils ne sont pas prescrits', () => {
  const criteria = plContractCriteria({
    critere_ev2_min_mpa: '50',
    critere_rapport_ev2_ev1_max: '2.2',
    source_criteres: 'CCTP',
  })
  assert.deepEqual(criteria, { ev2Min: '50', ratioMax: '2.2', source: 'CCTP' })
  assert.deepEqual(plContractCriteria({}), { ev2Min: '', ratioMax: '', source: '' })
})

test('la sélection du parc conserve l’équipement déjà enregistré', () => {
  const stored = plEquipmentValue({
    equipment_id: 4,
    equipment_code: 'PL-04',
    materiel: 'PL-04 — Plaque',
    equipment_snapshot: { equipment_id: 4, code: 'PL-04' },
  })
  assert.equal(stored.equipment_id, 4)
  assert.equal(plEquipmentPatch(stored).materiel, 'PL-04 — Plaque')
  assert.equal(plEquipmentPatch(null).equipment_id, null)
})

test('les signatures de réalisation déjà présentes sont relues', () => {
  const names = plSignedRealisation({
    document_signatures: {
      applicable: { realisation: [{ signature_display_name: 'Ada' }, { email: 'bia@nge.fr' }] },
    },
  })
  assert.equal(names, 'Ada, bia@nge.fr')
  assert.equal(plSignedRealisation({}), '')
})
